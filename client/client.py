import argparse
import queue
import socket
import ssl
import threading

from .protocol import encode_message, decode_message
from ..server.config import (
    SERVER_HOST,
    SERVER_PORT,
    TLS_ENABLED,
    CERTIFICATE_PATH,
)


class ChatClient:
    def __init__(self, host, port, tls=False):
        self.host = host
        self.port = port
        self.tls = tls
        self.socket = None
        self.incoming = queue.Queue()
        self.running = True
        self._rx_buffer = bytearray()

    def connect(self):
        raw_socket = socket.create_connection((self.host, self.port), timeout=10)
        if self.tls:
            context = ssl.create_default_context(
                ssl.Purpose.SERVER_AUTH,
                cafile=str(CERTIFICATE_PATH),
            )
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            self.socket = context.wrap_socket(raw_socket, server_hostname=self.host)
        else:
            self.socket = raw_socket
        self.socket.settimeout(None)
        thread = threading.Thread(target=self._receiver, daemon=True)
        thread.start()

    def close(self):
        self.running = False
        if self.socket:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.socket.close()
            except OSError:
                pass

    def send_command(self, command, data=None):
        payload = encode_message({
            "type": "COMMAND",
            "command": command,
            "data": data or {},
        })
        self.socket.sendall(payload)

    def receive_one(self, timeout=5):
        try:
            return self.incoming.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain_incoming(self):
        messages = []
        while True:
            try:
                messages.append(self.incoming.get_nowait())
            except queue.Empty:
                return messages

    def _receiver(self):
        while self.running:
            try:
                chunk = self.socket.recv(4096)
                if not chunk:
                    self.incoming.put({"type": "CONNECTION_CLOSED"})
                    return
                self._rx_buffer.extend(chunk)
                while b"\n" in self._rx_buffer:
                    newline = self._rx_buffer.find(b"\n")
                    raw = bytes(self._rx_buffer[:newline])
                    del self._rx_buffer[: newline + 1]
                    try:
                        self.incoming.put(decode_message(raw))
                    except (ValueError, UnicodeDecodeError) as error:
                        self.incoming.put({
                            "type": "ERROR",
                            "code": 109,
                            "message": str(error),
                        })
            except (ConnectionResetError, ConnectionAbortedError, OSError):
                if self.running:
                    self.incoming.put({"type": "CONNECTION_CLOSED"})
                return


def parse_args():
    parser = argparse.ArgumentParser(description="Cliente terminal ChatRoom")
    parser.add_argument("--host", default=SERVER_HOST)
    parser.add_argument("--port", type=int, default=SERVER_PORT)
    parser.add_argument("--tls", action="store_true", default=TLS_ENABLED)
    return parser.parse_args()


if __name__ == "__main__":
    from .interface import run_interface

    args = parse_args()
    run_interface(args.host, args.port, args.tls)
