import argparse
import socket
import ssl
import threading

from .auth import AuthManager
from .client_handler import ClientHandler
from .config import (
    DATABASE_PATH,
    SERVER_HOST,
    SERVER_PORT,
    TLS_ENABLED,
    CERTIFICATE_PATH,
    PRIVATE_KEY_PATH,
)
from .database import Database
from .room_manager import RoomManager


class ChatRoomServer:
    def __init__(self, host=SERVER_HOST, port=SERVER_PORT, tls=False):
        self.host = host
        self.port = port
        self.tls = tls
        self.database = Database(DATABASE_PATH)
        self.auth_manager = AuthManager(self.database)
        self.room_manager = RoomManager()
        self.room_manager.create_room("general")
        self.room_manager.create_room("tecnologia")
        self._connections = set()
        self._authenticated_usernames = {}
        self._connections_lock = threading.Lock()
        self._socket = None
        self._running = True

    def reserve_username(self, username, handler):
        with self._connections_lock:
            if username in self._authenticated_usernames:
                return False
            self._authenticated_usernames[username] = handler
            return True

    def release_username(self, username, handler):
        if not username:
            return
        with self._connections_lock:
            if self._authenticated_usernames.get(username) is handler:
                del self._authenticated_usernames[username]

    def broadcast_room(self, room_name, message, exclude=None):
        members = self.room_manager.get_members(room_name)
        with self._connections_lock:
            handlers = [
                handler
                for handler in self._connections
                if handler.username in members and handler is not exclude
            ]
        for handler in handlers:
            handler.send(message)

    def disconnect_handler(self, handler):
        room = handler.current_room
        username = handler.username
        if room and username:
            self.room_manager.leave_room(room, username)
            self.broadcast_room(
                room,
                {"type": "USER_LEFT", "room": room, "username": username},
            )
        if username:
            self.release_username(username, handler)
        with self._connections_lock:
            self._connections.discard(handler)
        handler.close()

    def _ssl_context(self):
        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        context.load_cert_chain(
            certfile=str(CERTIFICATE_PATH),
            keyfile=str(PRIVATE_KEY_PATH),
        )
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context

    def start(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind((self.host, self.port))
            server_socket.listen()
            server_socket.settimeout(0.25)
            self._socket = server_socket
            ssl_context = self._ssl_context() if self.tls else None
            print(
                f"ChatRoom servidor escuchando en {self.host}:{self.port} "
                f"({'TLS' if self.tls else 'TCP'})"
            )
            while self._running:
                try:
                    connection, address = server_socket.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if self._running:
                        raise
                    break
                connection.settimeout(600)
                if ssl_context:
                    try:
                        connection = ssl_context.wrap_socket(
                            connection,
                            server_side=True,
                            do_handshake_on_connect=False,
                        )
                    except ssl.SSLError as error:
                        print(f"Error TLS con {address}: {error}")
                        connection.close()
                        continue
                handler = ClientHandler(
                    connection,
                    address,
                    self.auth_manager,
                    self.room_manager,
                    self,
                )
                with self._connections_lock:
                    self._connections.add(handler)
                thread = threading.Thread(
                    target=handler.run,
                    name=f"ChatRoom-{address[0]}:{address[1]}",
                    daemon=True,
                )
                thread.start()

    def stop(self):
        self._running = False
        if self._socket:
            try:
                self._socket.close()
            except OSError:
                pass
        with self._connections_lock:
            connections = list(self._connections)
        for handler in connections:
            handler.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Servidor TCP ChatRoom")
    parser.add_argument("--host", default=SERVER_HOST)
    parser.add_argument("--port", type=int, default=SERVER_PORT)
    parser.add_argument("--tls", action="store_true", default=TLS_ENABLED)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    ChatRoomServer(host=args.host, port=args.port, tls=args.tls).start()
