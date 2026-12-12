import json
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path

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


class ServerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        self.database_path = Path(self.temp_directory.name) / "chat.db"
        self.port = free_port()
        server_module.DATABASE_PATH = self.database_path
        self.server = ChatRoomServer(host="127.0.0.1", port=self.port, tls=False)
        self.thread = threading.Thread(target=self.server.start, daemon=True)
        self.thread.start()
        time.sleep(0.1)

    def tearDown(self):
        self.server.stop()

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


@unittest.skipUnless(__import__("shutil").which("openssl"), "OpenSSL no está instalado")
class TLSServerTest(unittest.TestCase):
    def test_tls_handshake_and_message(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            certificate = directory_path / "server.crt"
            key = directory_path / "server.key"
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

            port = free_port()
            server_module.DATABASE_PATH = directory_path / "chat.db"
            server_module.CERTIFICATE_PATH = certificate
            server_module.PRIVATE_KEY_PATH = key
            server = ChatRoomServer(host="127.0.0.1", port=port, tls=True)
            thread = threading.Thread(target=server.start, daemon=True)
            thread.start()
            time.sleep(0.2)
            context = ssl.create_default_context(
                ssl.Purpose.SERVER_AUTH,
                cafile=str(certificate),
            )
            raw = socket.create_connection(("127.0.0.1", port), timeout=3)
            tls_socket = context.wrap_socket(raw, server_hostname="127.0.0.1")
            send_command(tls_socket, "QUIT")
            response = receive_message(tls_socket)
            self.assertEqual(response["type"], "SUCCESS")
            tls_socket.close()
            server.stop()
