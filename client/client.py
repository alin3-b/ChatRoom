import argparse
import queue
import socket
import ssl
import threading
import time

from .protocol import encode_message, decode_message
from ..server.config import (
    CLIENT_HOST,
    SERVER_PORT,
    TLS_ENABLED,
    CERTIFICATE_PATH,
)


class ChatClient:
    _ASYNC_MESSAGE_TYPES = {
        "MESSAGE",
        "USER_JOINED",
        "USER_LEFT",
        "SERVER_NOTICE",
        "CONNECTION_CLOSED",
    }

    def __init__(self, host, port, tls=False):
        self.host = host
        self.port = port
        self.tls = tls
        self.socket = None
        self.incoming = queue.Queue()
        self.events = queue.Queue()
        self.running = True
        self._rx_buffer = bytearray()

    def connect(self):
        raw_socket = socket.create_connection((self.host, self.port), timeout=10)
        try:
            if self.tls:
                context = ssl.create_default_context(
                    ssl.Purpose.SERVER_AUTH,
                    cafile=str(CERTIFICATE_PATH),
                )
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                self.socket = context.wrap_socket(raw_socket, server_hostname=self.host)
            else:
                self.socket = raw_socket
        except (OSError, ssl.SSLError):
            raw_socket.close()
            raise
        self.socket.settimeout(None)
        self.running = True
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
        if not self.socket or not self.running:
            raise OSError("No hay una conexión activa con el servidor")
        payload = encode_message({
            "type": "COMMAND",
            "command": command,
            "data": data or {},
        })
        self.socket.sendall(payload)

    def receive_one(self, timeout=5):
        end_time = time.monotonic() + timeout
        while True:
            remaining = max(0, end_time - time.monotonic())
            try:
                message = self.incoming.get(timeout=remaining)
            except queue.Empty:
                return None
            if message.get("type") not in self._ASYNC_MESSAGE_TYPES:
                return message
            if message.get("type") == "CONNECTION_CLOSED":
                return message

    def receive_event(self, timeout=0):
        try:
            return self.events.get(timeout=timeout)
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
                    if self.running:
                        self._mark_disconnected()
                    return
                self._rx_buffer.extend(chunk)
                while b"\n" in self._rx_buffer:
                    newline = self._rx_buffer.find(b"\n")
                    raw = bytes(self._rx_buffer[:newline])
                    del self._rx_buffer[: newline + 1]
                    try:
                        message = decode_message(raw)
                        if message.get("type") in self._ASYNC_MESSAGE_TYPES:
                            self.events.put(message)
                            if message.get("type") == "CONNECTION_CLOSED":
                                self.incoming.put(message)
                        else:
                            self.incoming.put(message)
                    except (ValueError, UnicodeDecodeError) as error:
                        message = {
                            "type": "ERROR",
                            "code": 109,
                            "message": str(error),
                        }
                        self.incoming.put(message)
            except (ConnectionResetError, ConnectionAbortedError, OSError):
                if self.running:
                    self._mark_disconnected()
                return

    def _mark_disconnected(self):
        self.running = False
        message = {"type": "CONNECTION_CLOSED"}
        self.incoming.put(message)
        self.events.put(message)


def parse_args():
    parser = argparse.ArgumentParser(description="Cliente terminal ChatRoom")
    parser.add_argument("--host", default=CLIENT_HOST)
    parser.add_argument("--port", type=int, default=SERVER_PORT)
    parser.add_argument("--tls", action="store_true", default=TLS_ENABLED)
    return parser.parse_args()


if __name__ == "__main__":
    from .interface import run_interface

    args = parse_args()
    run_interface(args.host, args.port, args.tls)
