import io
import os
import pty
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
import termios

from ChatRoom.client.client import ChatClient
from ChatRoom.client.interface import read_line


@unittest.skipUnless(os.name == "posix", "La prueba de terminal requiere PTY POSIX")
class TerminalRealtimeTests(unittest.TestCase):
    def test_event_displays_and_preserves_line_before_enter(self):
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
