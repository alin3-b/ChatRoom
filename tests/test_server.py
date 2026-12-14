import json
import os
import socket
import ssl
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path

from ChatRoom.client.client import ChatClient
from ChatRoom.client import client as client_module
from ChatRoom.server import server as server_module
from ChatRoom.server.server import ChatRoomServer


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def send_command(sock, command, data=None):
    message = {
        "type": "COMMAND",
        "command": command,
        "data": data or {},
    }
    sock.sendall(json.dumps(message).encode("utf-8") + b"\n")


def receive_message(sock, timeout=3):
    sock.settimeout(timeout)
    buffer = bytearray()
    while b"\n" not in buffer:
        chunk = sock.recv(4096)
        if not chunk:
            return None
        buffer.extend(chunk)
    newline = buffer.find(b"\n")
    return json.loads(bytes(buffer[:newline]).decode("utf-8"))


class JsonLinePeer:
    def __init__(self, connection):
        self.connection = connection
        self.buffer = bytearray()

    def send_command(self, command, data=None):
        send_command(self.connection, command, data)

    def send_bytes(self, payload):
        self.connection.sendall(payload)

    def receive(self, timeout=3):
        self.connection.settimeout(timeout)
        while b"\n" not in self.buffer:
            chunk = self.connection.recv(4096)
            if not chunk:
                return None
            self.buffer.extend(chunk)
        newline = self.buffer.find(b"\n")
        frame = bytes(self.buffer[:newline])
        del self.buffer[: newline + 1]
        return json.loads(frame.decode("utf-8"))

    def receive_until(self, message_type, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = self.receive(max(0.01, deadline - time.monotonic()))
            if message and message.get("type") == message_type:
                return message
        return None

    def close(self):
        self.connection.close()

    def close_abruptly(self):
        self.connection.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_LINGER,
            struct.pack("ii", 1, 0),
        )
        self.connection.close()


class ServerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        original_database_path = server_module.DATABASE_PATH
        self.addCleanup(
            setattr,
            server_module,
            "DATABASE_PATH",
            original_database_path,
        )
        self.database_path = Path(self.temp_directory.name) / "chat.db"
        self.port = free_port()
        server_module.DATABASE_PATH = self.database_path
        self.server = ChatRoomServer(port=self.port, tls=False)
        self.assertEqual(self.server.host, "0.0.0.0")
        self.thread = threading.Thread(target=self.server.start, daemon=True)
        self.thread.start()
        time.sleep(0.1)

    def tearDown(self):
        self.server.stop()
        self.thread.join(timeout=1)

    def connect_client(self, username):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        sock.settimeout(3)
        send_command(sock, "REGISTER", {
            "username": username,
            "password": "contraseñaSegura",
        })
        register = receive_message(sock)
        self.assertEqual(register["type"], "SUCCESS")
        send_command(sock, "LOGIN", {
            "username": username,
            "password": "contraseñaSegura",
        })
        login = receive_message(sock)
        self.assertEqual(login["type"], "SUCCESS")
        return sock

    def receive_until(self, sock, message_type):
        for _ in range(20):
            message = receive_message(sock)
            if message and message.get("type") == message_type:
                return message
        return None

    def test_four_clients_and_room_isolation(self):
        clients = [self.connect_client(f"user{i}") for i in range(1, 5)]
        try:
            send_command(clients[0], "JOIN_ROOM", {"name": "general"})
            self.receive_until(clients[0], "SUCCESS")
            send_command(clients[1], "JOIN_ROOM", {"name": "general"})
            self.receive_until(clients[1], "SUCCESS")
            send_command(clients[2], "JOIN_ROOM", {"name": "tecnologia"})
            self.receive_until(clients[2], "SUCCESS")

            send_command(clients[0], "MESSAGE", {"text": "solo general"})
            first = self.receive_until(clients[0], "MESSAGE")
            second = self.receive_until(clients[1], "MESSAGE")
            self.assertEqual(first["text"], "solo general")
            self.assertEqual(second["text"], "solo general")

            clients[2].settimeout(0.25)
            try:
                isolated = receive_message(clients[2], timeout=0.25)
            except socket.timeout:
                isolated = None
            self.assertIsNone(isolated)
        finally:
            for client in clients:
                client.close()

    def test_bad_format_does_not_crash_server(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        sock.sendall(b"not-json\n")
        response = receive_message(sock)
        self.assertEqual(response["type"], "ERROR")
        self.assertEqual(response["code"], 109)
        sock.close()

    def test_registration_validation_details_and_connection_reuse(self):
        peer = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        try:
            peer.send_command(
                "REGISTER",
                {"username": "ab", "password": "12345678"},
            )
            response = peer.receive()
            self.assertEqual(response["error"], "INVALID_USERNAME")
            self.assertIn("mínimo es 3", response["reason"])

            peer.send_command(
                "REGISTER",
                {"username": "a" * 21, "password": "12345678"},
            )
            response = peer.receive()
            self.assertEqual(response["error"], "INVALID_USERNAME")
            self.assertIn("máximo es 20", response["reason"])

            peer.send_command("REGISTER", {"username": "", "password": ""})
            response = peer.receive()
            self.assertEqual((response["code"], response["error"]), (110, "INVALID_USERNAME"))
            self.assertIn("obligatorio", response["reason"])
            self.assertTrue(response["details"])
            self.assertTrue(response["solution"])

            peer.send_command(
                "REGISTER",
                {"username": "aline", "password": ""},
            )
            response = peer.receive()
            self.assertEqual(response["error"], "INVALID_PASSWORD")
            self.assertIn("obligatoria", response["reason"])

            peer.send_command(
                "REGISTER",
                {"username": "aline", "password": "short"},
            )
            response = peer.receive()
            self.assertEqual((response["code"], response["error"]), (110, "INVALID_PASSWORD"))
            self.assertIn("mínimo es 8", response["reason"])
            self.assertIn("8 y 64", response["details"][0])

            peer.send_command(
                "REGISTER",
                {"username": "aline", "password": "p" * 65},
            )
            response = peer.receive()
            self.assertEqual(response["error"], "INVALID_PASSWORD")
            self.assertIn("máximo es 64", response["reason"])
            self.assertIn("65", response["details"][1])

            peer.send_command(
                "REGISTER",
                {"username": "aline", "password": "12345678"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command(
                "REGISTER",
                {"username": "aline", "password": "12345678"},
            )
            response = peer.receive()
            self.assertEqual((response["code"], response["error"]), (102, "USER_ALREADY_REGISTERED"))

            peer.send_command(
                "LOGIN",
                {"username": "aline", "password": "12345678"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
        finally:
            peer.close()

    def test_login_errors_do_not_disclose_username_existence(self):
        known = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        unknown = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        peers = (known, unknown)
        try:
            known.send_command(
                "REGISTER",
                {"username": "knownuser", "password": "correct-password"},
            )
            self.assertEqual(known.receive()["type"], "SUCCESS")

            known.send_command(
                "LOGIN",
                {"username": "knownuser", "password": "wrong-password"},
            )
            unknown.send_command(
                "LOGIN",
                {"username": "missinguser", "password": "wrong-password"},
            )
            known_error = known.receive()
            unknown_error = unknown.receive()
            self.assertEqual(known_error["code"], 101)
            self.assertEqual(
                known_error["message"],
                "No se pudo iniciar sesión. Las credenciales no son válidas o el "
                "acceso no está disponible temporalmente. Verifica tus datos e "
                "intenta nuevamente más tarde.",
            )
            self.assert_auth_errors_equal(known_error, unknown_error)

            for attempt in range(4):
                known.send_command(
                    "LOGIN",
                    {"username": "knownuser", "password": "wrong-password"},
                )
                locked_error = known.receive()
                self.assert_auth_errors_equal(known_error, locked_error)
                self.assertEqual(
                    self.server.database.get_user("knownuser")["failed_attempts"],
                    attempt + 2,
                )

            locked_user = self.server.database.get_user("knownuser")
            self.assertIsNotNone(locked_user["locked_until"])
            self.assertEqual(locked_user["failed_attempts"], 5)

            known.send_command(
                "LOGIN",
                {"username": "knownuser", "password": "correct-password"},
            )
            blocked_correct_password = known.receive()
            self.assert_auth_errors_equal(known_error, blocked_correct_password)
            self.assertEqual(
                self.server.database.get_user("knownuser")["failed_attempts"],
                5,
            )

            active = self.connect_client("activeuser")
            self.addCleanup(active.close)
            unknown.send_command(
                "LOGIN",
                {"username": "activeuser", "password": "wrong-password"},
            )
            active_error = unknown.receive()
            self.assert_auth_errors_equal(known_error, active_error)
        finally:
            for peer in peers:
                peer.close()

    def assert_auth_errors_equal(self, expected, actual):
        self.assertEqual(actual["type"], "ERROR")
        self.assertEqual(actual["code"], 101)
        self.assertEqual(actual, expected)

    def test_message_validation_details_and_recovery(self):
        peer = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        try:
            peer.send_command(
                "REGISTER",
                {"username": "msguser", "password": "12345678"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command(
                "LOGIN",
                {"username": "msguser", "password": "12345678"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command("JOIN_ROOM", {"name": "general"})
            self.assertEqual(peer.receive()["type"], "SUCCESS")

            peer.send_command("MESSAGE", {"text": ""})
            empty_error = peer.receive()
            self.assertEqual((empty_error["code"], empty_error["error"]), (108, "EMPTY_MESSAGE"))
            self.assertTrue(empty_error["solution"])

            peer.send_command("MESSAGE", {"text": "x" * 501})
            long_error = peer.receive()
            self.assertEqual((long_error["code"], long_error["error"]), (108, "MESSAGE_TOO_LONG"))
            self.assertIn("500", long_error["details"][0])
            self.assertIn("501", long_error["details"][1])

            valid_text = "x" * 500
            peer.send_command("MESSAGE", {"text": valid_text})
            delivered = peer.receive()
            self.assertEqual(delivered["type"], "MESSAGE")
            self.assertEqual(delivered["text"], valid_text)
        finally:
            peer.close()

    def test_chat_client_receives_without_user_input(self):
        first = ChatClient("127.0.0.1", self.port)
        second = ChatClient("127.0.0.1", self.port)
        clients = (first, second)
        try:
            for index, client in enumerate(clients, start=1):
                client.connect()
                client.send_command(
                    "REGISTER",
                    {"username": f"live{index}", "password": "contraseñaSegura"},
                )
                self.assertEqual(client.receive_one(3)["type"], "SUCCESS")
                client.send_command(
                    "LOGIN",
                    {"username": f"live{index}", "password": "contraseñaSegura"},
                )
                self.assertEqual(client.receive_one(3)["type"], "SUCCESS")

            first.send_command("JOIN_ROOM", {"name": "general"})
            self.assertEqual(first.receive_one(3)["type"], "SUCCESS")
            second.send_command("JOIN_ROOM", {"name": "general"})
            self.assertEqual(second.receive_one(3)["type"], "SUCCESS")
            second.send_command("MESSAGE", {"text": "mensaje en tiempo real"})

            # No input or queue-drain call is made on the receiving client.
            received = first.receive_event(3)
            while received and received.get("type") != "MESSAGE":
                received = first.receive_event(3)
            self.assertIsNotNone(received)
            self.assertEqual(received["text"], "mensaje en tiempo real")
        finally:
            for client in clients:
                client.close()

    def test_abrupt_disconnect_cleans_room_and_allows_reconnect(self):
        client = self.connect_client("reconnect")
        send_command(client, "JOIN_ROOM", {"name": "general"})
        self.receive_until(client, "SUCCESS")
        client.close()

        deadline = time.monotonic() + 3
        while (
            self.server.room_manager.get_members("general")
            and time.monotonic() < deadline
        ):
            time.sleep(0.02)
        self.assertNotIn(
            "reconnect",
            self.server.room_manager.get_members("general"),
        )

        replacement = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        try:
            send_command(
                replacement,
                "LOGIN",
                {"username": "reconnect", "password": "contraseñaSegura"},
            )
            response = receive_message(replacement)
            self.assertEqual(response["type"], "SUCCESS")
        finally:
            replacement.close()

    def test_server_stop_notifies_connected_client(self):
        client = ChatClient("127.0.0.1", self.port)
        client.connect()
        self.server.stop()
        event = client.receive_event(3)
        self.assertEqual(event["type"], "CONNECTION_CLOSED")
        client.close()

    def test_fragmented_and_coalesced_json_lines(self):
        peer = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        try:
            register = json.dumps({
                "type": "COMMAND",
                "command": "REGISTER",
                "data": {"username": "frames", "password": "contraseñaSegura"},
            }).encode("utf-8") + b"\n"
            peer.send_bytes(register[:9])
            time.sleep(0.02)
            peer.send_bytes(register[9:])
            self.assertEqual(peer.receive()["type"], "SUCCESS")

            peer.send_command(
                "LOGIN",
                {"username": "frames", "password": "contraseñaSegura"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")

            list_rooms = json.dumps({
                "type": "COMMAND",
                "command": "LIST_ROOMS",
                "data": {},
            }).encode("utf-8") + b"\n"
            peer.send_bytes(list_rooms + list_rooms)
            self.assertEqual(peer.receive()["type"], "ROOM_LIST")
            self.assertEqual(peer.receive()["type"], "ROOM_LIST")
        finally:
            peer.close()

    def test_unknown_commands_and_session_state_transitions(self):
        peer = JsonLinePeer(
            socket.create_connection(("127.0.0.1", self.port), timeout=3)
        )
        try:
            peer.send_command("NOT_A_COMMAND")
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 100))

            peer.send_command("LIST_ROOMS")
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 103))

            peer.send_command(
                "REGISTER",
                {"username": "states", "password": "contraseñaSegura"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command(
                "LOGIN",
                {"username": "states", "password": "contraseñaSegura"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")

            peer.send_command("MESSAGE", {"text": "fuera de sala"})
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 106))
            peer.send_command("JOIN_ROOM", {"name": "no-existe"})
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 104))

            peer.send_command("JOIN_ROOM", {"name": "general"})
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command("JOIN_ROOM", {"name": "tecnologia"})
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 111))

            peer.send_command("LEAVE_ROOM")
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command("LIST_ROOMS")
            self.assertEqual(peer.receive()["type"], "ROOM_LIST")
            peer.send_command("LOGOUT")
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command("CREATE_ROOM", {"name": "logged-out"})
            response = peer.receive()
            self.assertEqual((response["type"], response["code"]), ("ERROR", 103))
        finally:
            peer.close()

    @unittest.skipUnless(os.name == "posix", "El reset TCP automatizado requiere POSIX")
    def test_rst_disconnect_preserves_other_clients_and_allows_reconnect(self):
        def authenticated_peer(username):
            peer = JsonLinePeer(
                socket.create_connection(("127.0.0.1", self.port), timeout=3)
            )
            peer.send_command(
                "REGISTER",
                {"username": username, "password": "contraseñaSegura"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command(
                "LOGIN",
                {"username": username, "password": "contraseñaSegura"},
            )
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            peer.send_command("JOIN_ROOM", {"name": "general"})
            self.assertEqual(peer.receive()["type"], "SUCCESS")
            return peer

        disconnected = authenticated_peer("resetuser")
        first = authenticated_peer("firstlive")
        second = authenticated_peer("secondlive")
        try:
            disconnected.close_abruptly()

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with self.server._connections_lock:
                    session_released = "resetuser" not in self.server._authenticated_usernames
                member_removed = "resetuser" not in self.server.room_manager.get_members("general")
                if session_released and member_removed:
                    break
                time.sleep(0.02)
            self.assertTrue(session_released)
            self.assertTrue(member_removed)

            first.send_command("MESSAGE", {"text": "first sigue activo"})
            self.assertEqual(first.receive_until("MESSAGE")["text"], "first sigue activo")
            self.assertEqual(second.receive_until("MESSAGE")["text"], "first sigue activo")
            second.send_command("MESSAGE", {"text": "second sigue activo"})
            self.assertEqual(first.receive_until("MESSAGE")["text"], "second sigue activo")
            self.assertEqual(second.receive_until("MESSAGE")["text"], "second sigue activo")

            reconnected = JsonLinePeer(
                socket.create_connection(("127.0.0.1", self.port), timeout=3)
            )
            try:
                reconnected.send_command(
                    "LOGIN",
                    {"username": "resetuser", "password": "contraseñaSegura"},
                )
                self.assertEqual(reconnected.receive()["type"], "SUCCESS")
                reconnected.send_command("JOIN_ROOM", {"name": "general"})
                self.assertEqual(reconnected.receive()["type"], "SUCCESS")

                first.send_command("MESSAGE", {"text": "reconexion correcta"})
                self.assertEqual(first.receive_until("MESSAGE")["text"], "reconexion correcta")
                self.assertEqual(second.receive_until("MESSAGE")["text"], "reconexion correcta")
                self.assertEqual(reconnected.receive_until("MESSAGE")["text"], "reconexion correcta")
            finally:
                reconnected.close()
        finally:
            first.close()
            second.close()


@unittest.skipUnless(__import__("shutil").which("openssl"), "OpenSSL no está instalado")
class TLSServerTest(unittest.TestCase):
    def test_tls_handshake_and_message(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            original_server_paths = (
                server_module.DATABASE_PATH,
                server_module.CERTIFICATE_PATH,
                server_module.PRIVATE_KEY_PATH,
            )
            original_client_certificate = client_module.CERTIFICATE_PATH
            certificate = directory_path / "server.crt"
            key = directory_path / "server.key"
            untrusted_certificate = directory_path / "untrusted.crt"
            untrusted_key = directory_path / "untrusted.key"
            import subprocess

            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048",
                    "-keyout", str(key), "-out", str(certificate),
                    "-days", "1", "-nodes",
                    "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048",
                    "-keyout", str(untrusted_key), "-out", str(untrusted_certificate),
                    "-days", "1", "-nodes",
                    "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            port = free_port()
            server_module.DATABASE_PATH = directory_path / "chat.db"
            server_module.CERTIFICATE_PATH = certificate
            server_module.PRIVATE_KEY_PATH = key
            server = ChatRoomServer(host="127.0.0.1", port=port, tls=True)
            thread = threading.Thread(target=server.start, daemon=True)
            thread.start()
            tls_clients = []
            try:
                deadline = time.monotonic() + 3
                while server._socket is None and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertIsNotNone(server._socket, "El servidor TLS no inició")

                client_module.CERTIFICATE_PATH = untrusted_certificate
                untrusted_client = ChatClient("127.0.0.1", port, tls=True)
                with self.assertRaises(ssl.SSLCertVerificationError):
                    untrusted_client.connect()

                client_module.CERTIFICATE_PATH = certificate
                for username in ("tlsalice", "tlsbob"):
                    client = ChatClient("127.0.0.1", port, tls=True)
                    client.connect()
                    tls_clients.append(client)
                    client.send_command(
                        "REGISTER",
                        {"username": username, "password": "contraseñaSegura"},
                    )
                    response = client.receive_one(3)
                    self.assertIsNotNone(response, f"Sin respuesta de registro TLS: {client.receive_event()}")
                    self.assertEqual(response["type"], "SUCCESS")
                    client.send_command(
                        "LOGIN",
                        {"username": username, "password": "contraseñaSegura"},
                    )
                    self.assertEqual(client.receive_one(3)["type"], "SUCCESS")

                first, second = tls_clients
                first.send_command("JOIN_ROOM", {"name": "general"})
                self.assertEqual(first.receive_one(3)["type"], "SUCCESS")
                second.send_command("JOIN_ROOM", {"name": "general"})
                self.assertEqual(second.receive_one(3)["type"], "SUCCESS")
                first.send_command("MESSAGE", {"text": "mensaje protegido"})

                received = second.receive_event(3)
                while received and received.get("type") != "MESSAGE":
                    received = second.receive_event(3)
                self.assertIsNotNone(received)
                self.assertEqual(received["text"], "mensaje protegido")

                first.send_command("QUIT")
                self.assertEqual(first.receive_one(3)["type"], "SUCCESS")
            finally:
                for client in tls_clients:
                    client.close()
                server.stop()
                thread.join(timeout=1)
                (
                    server_module.DATABASE_PATH,
                    server_module.CERTIFICATE_PATH,
                    server_module.PRIVATE_KEY_PATH,
                ) = original_server_paths
                client_module.CERTIFICATE_PATH = original_client_certificate
