import io
import os
import pty
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from ChatRoom.client.client import ChatClient
from ChatRoom.client.interface import print_message, read_line, register_account
from ChatRoom.server.protocol import error_message


@unittest.skipUnless(os.name == "posix", "La prueba de terminal requiere PTY POSIX")
class TerminalRealtimeTests(unittest.TestCase):
    def test_event_displays_and_preserves_line_before_enter(self):
        import termios

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original_stdin = sys.stdin
        terminal_input = os.fdopen(os.dup(slave), "r", buffering=1)
        self.addCleanup(terminal_input.close)
        sys.stdin = terminal_input
        self.addCleanup(setattr, sys, "stdin", original_stdin)

        client = ChatClient("unused", 0)
        output = io.StringIO()
        result = {}

        with redirect_stdout(output):
            reader = threading.Thread(
                target=lambda: result.setdefault("text", read_line(client, "> ")),
                daemon=True,
            )
            reader.start()
            deadline = time.monotonic() + 2
            while (
                termios.tcgetattr(slave)[3] & termios.ICANON
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
            try:
                self.assertFalse(termios.tcgetattr(slave)[3] & termios.ICANON)
                os.write(master, b"draft")
                deadline = time.monotonic() + 2
                while "> draft" not in output.getvalue() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertIn("> draft", output.getvalue())

                client.events.put({
                    "type": "MESSAGE",
                    "room": "general",
                    "username": "aline",
                    "text": "mensaje instantaneo",
                })
                deadline = time.monotonic() + 2
                while (
                    "mensaje instantaneo" not in output.getvalue()
                    and time.monotonic() < deadline
                ):
                    time.sleep(0.01)
                self.assertIn("mensaje instantaneo", output.getvalue())
                self.assertIn("> draft", output.getvalue())
            finally:
                os.write(master, b"\n")
                reader.join(timeout=2)

        self.assertFalse(reader.is_alive())
        self.assertEqual(result["text"], "draft")


class ClientErrorDisplayTests(unittest.TestCase):
    def test_error_output_includes_category_cause_details_and_solution(self):
        response = error_message(
            110,
            error="INVALID_PASSWORD",
            message="La contraseña no cumple los requisitos.",
            reason="La contraseña tiene 5 caracteres; el mínimo es 8.",
            details=["Debe contener entre 8 y 64 caracteres."],
            solution="Corrige la contraseña e inténtalo nuevamente.",
        )
        output = io.StringIO()
        with redirect_stdout(output):
            print_message(response)
        rendered = output.getvalue()
        self.assertIn("[ERROR 110 INVALID_PASSWORD]", rendered)
        self.assertIn("La contraseña tiene 5 caracteres", rendered)
        self.assertIn("Debe contener entre 8 y 64 caracteres", rendered)
        self.assertIn("Corrige la contraseña", rendered)

    def test_connection_closed_includes_recovery_guidance(self):
        output = io.StringIO()
        with redirect_stdout(output):
            print_message({"type": "CONNECTION_CLOSED"})
        rendered = output.getvalue()
        self.assertIn("Se perdió la conexión", rendered)
        self.assertIn("verifica el servidor", rendered)
        self.assertIn("vuelve a conectar", rendered)

    def test_registration_reprompts_only_invalid_field(self):
        class FakeClient:
            def __init__(self):
                self.commands = []
                self.responses = [
                    error_message(
                        110,
                        error="INVALID_USERNAME",
                        message="Nombre inválido.",
                        reason="El nombre es demasiado corto.",
                        details=["Mínimo: 3 caracteres."],
                        solution="Corrige el nombre.",
                    ),
                    error_message(
                        110,
                        error="INVALID_PASSWORD",
                        message="Contraseña inválida.",
                        reason="La contraseña es demasiado corta.",
                        details=["Mínimo: 8 caracteres."],
                        solution="Corrige la contraseña.",
                    ),
                    {"type": "SUCCESS", "message": "Usuario registrado"},
                ]

            def send_command(self, command, data):
                self.commands.append((command, data))

            def receive_one(self, timeout):
                return self.responses.pop(0)

        client = FakeClient()
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch(
                "ChatRoom.client.interface.read_text",
                side_effect=["ab", "aline"],
            ) as read_text,
            patch(
                "ChatRoom.client.interface.getpass",
                side_effect=["short", "12345678"],
            ) as getpass,
        ):
            registered = register_account(client)

        self.assertTrue(registered)
        self.assertEqual(read_text.call_count, 2)
        self.assertEqual(getpass.call_count, 2)
        self.assertEqual(
            [data for _, data in client.commands],
            [
                {"username": "ab", "password": "short"},
                {"username": "aline", "password": "short"},
                {"username": "aline", "password": "12345678"},
            ],
        )
