import queue
import socket
import ssl
import threading

from .config import MAX_FRAME_BYTES, MAX_MESSAGE_LENGTH, MAX_PENDING_MESSAGES
from .protocol import (
    ERROR_CODES,
    decode_message,
    encode_message,
    error_message,
    success_message,
)


class ClientHandler:
    def __init__(self, connection, address, auth_manager, room_manager, server):
        self.connection = connection
        self.address = address
        self.auth_manager = auth_manager
        self.room_manager = room_manager
        self.server = server
        self.state = "CONNECTED"
        self.username = None
        self.current_room = None
        self._rx_buffer = bytearray()
        self._outgoing = queue.Queue(maxsize=MAX_PENDING_MESSAGES)
        self._closed = threading.Event()

    def run(self):
        try:
            if isinstance(self.connection, ssl.SSLSocket):
                self.connection.do_handshake()
            writer = threading.Thread(
                target=self._write_messages,
                name=f"ChatRoom-writer-{self.address[0]}:{self.address[1]}",
                daemon=True,
            )
            writer.start()
            while True:
                raw = self._read_frame()
                if raw is None:
                    break
                try:
                    message = decode_message(raw)
                    should_continue = self._handle_message(message)
                    if not should_continue:
                        self._outgoing.join()
                        break
                except UnicodeDecodeError:
                    self.send(error_message(ERROR_CODES["BAD_FORMAT"], "Codificación UTF-8 inválida"))
                except ValueError as error:
                    self.send(error_message(ERROR_CODES["BAD_FORMAT"], str(error)))
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError, ValueError):
            pass
        finally:
            self.server.disconnect_handler(self)

    def _read_frame(self):
        while True:
            newline = self._rx_buffer.find(b"\n")
            if newline >= 0:
                frame = bytes(self._rx_buffer[:newline])
                del self._rx_buffer[: newline + 1]
                return frame
            if len(self._rx_buffer) > MAX_FRAME_BYTES:
                raise ValueError("Mensaje demasiado grande")
            try:
                chunk = self.connection.recv(1024)
            except socket.timeout:
                return None
            if not chunk:
                return None
            self._rx_buffer.extend(chunk)

    def send(self, message):
        try:
            payload = encode_message(message)
            self._outgoing.put_nowait(payload)
            return True
        except queue.Full:
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return False

    def _write_messages(self):
        while not self._closed.is_set():
            try:
                payload = self._outgoing.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                self.connection.sendall(payload)
            except OSError:
                self.close()
                self._discard_queued_messages()
                return
            finally:
                self._outgoing.task_done()

    def _discard_queued_messages(self):
        while True:
            try:
                self._outgoing.get_nowait()
            except queue.Empty:
                return
            self._outgoing.task_done()

    def close(self):
        self._closed.set()
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.connection.close()
        except OSError:
            pass

    def _handle_message(self, message):
        if message.get("type") != "COMMAND":
            self.send(error_message(ERROR_CODES["BAD_FORMAT"], "Se esperaba type=COMMAND"))
            return True

        command = message.get("command")
        data = message.get("data")
        if not isinstance(command, str) or not isinstance(data, dict):
            self.send(error_message(ERROR_CODES["BAD_FORMAT"], "Comando o datos inválidos"))
            return True

        handlers = {
            "REGISTER": self._register,
            "LOGIN": self._login,
            "LOGOUT": self._logout,
            "LIST_ROOMS": self._list_rooms,
            "CREATE_ROOM": self._create_room,
            "JOIN_ROOM": self._join_room,
            "LEAVE_ROOM": self._leave_room,
            "MESSAGE": self._message,
            "QUIT": self._quit,
        }
        handler = handlers.get(command.upper())
        if handler is None:
            self.send(error_message(ERROR_CODES["UNKNOWN_COMMAND"], "Comando desconocido"))
            return True
        return handler(data)

    def _require_authenticated(self):
        if self.state not in ("AUTHENTICATED", "IN_ROOM"):
            self.send(error_message(ERROR_CODES["NOT_AUTHENTICATED"], "Usuario no autenticado"))
            return False
        return True

    def _register(self, data):
        if self.state != "CONNECTED":
            self.send(error_message(ERROR_CODES["ALREADY_AUTHENTICATED"], "Debe cerrar sesión"))
            return True
        username = data.get("username")
        password = data.get("password")
        success, message = self.auth_manager.register(username, password)
        if not success:
            code = ERROR_CODES["USER_EXISTS"] if "registrado" in message else ERROR_CODES["INVALID_DATA"]
            self.send(error_message(code, message))
        else:
            self.send(success_message(message))
        return True

    def _login(self, data):
        if self.state != "CONNECTED":
            self.send(error_message(ERROR_CODES["ALREADY_AUTHENTICATED"], "Sesión ya iniciada"))
            return True
        username = data.get("username")
        password = data.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            self.send(error_message(ERROR_CODES["BAD_FORMAT"], "Credenciales inválidas"))
            return True
        if not self.server.reserve_username(username, self):
            self.send(error_message(ERROR_CODES["ALREADY_CONNECTED"], "Usuario ya conectado"))
            return True

        success, message, status = self.auth_manager.login(username, password)
        if not success:
            self.server.release_username(username, self)
            code = ERROR_CODES["LOGIN_LOCKED"] if status == "locked" else ERROR_CODES["BAD_CREDENTIALS"]
            self.send(error_message(code, message))
        else:
            self.username = username
            self.state = "AUTHENTICATED"
            self.send(success_message(message, {"username": username}))
        return True

    def _logout(self, data):
        if not self._require_authenticated():
            return True
        self._leave_room_silently()
        self.state = "CONNECTED"
        self.server.release_username(self.username, self)
        self.username = None
        self.send(success_message("Sesión cerrada"))
        return True

    def _list_rooms(self, data):
        if not self._require_authenticated():
            return True
        self.send({"type": "ROOM_LIST", "rooms": self.room_manager.list_rooms()})
        return True

    def _create_room(self, data):
        if not self._require_authenticated():
            return True
        name = data.get("name")
        if not self.room_manager.create_room(name):
            self.send(error_message(ERROR_CODES["INVALID_DATA"], "Sala inválida o ya existente"))
            return True
        self.send(success_message("Sala creada", {"name": name.strip()}))
        return True

    def _join_room(self, data):
        if not self._require_authenticated():
            return True
        name = data.get("name")
        if not isinstance(name, str):
            self.send(error_message(ERROR_CODES["BAD_FORMAT"], "Nombre de sala inválido"))
            return True
        if self.current_room:
            self.send(error_message(ERROR_CODES["ALREADY_IN_ROOM"], "Primero debe salir de la sala actual"))
            return True
        result = self.room_manager.join_room(name, self.username)
        if result == "missing":
            self.send(error_message(ERROR_CODES["ROOM_NOT_FOUND"], "Sala inexistente"))
        elif result == "already":
            self.send(error_message(ERROR_CODES["ALREADY_IN_ROOM"], "Ya pertenece a la sala"))
        else:
            self.current_room = name
            self.state = "IN_ROOM"
            self.send(success_message("Entró a la sala", {"name": name}))
            self.server.broadcast_room(
                name,
                {"type": "USER_JOINED", "room": name, "username": self.username},
                exclude=self,
            )
        return True

    def _leave_room_silently(self):
        if self.current_room:
            room = self.current_room
            self.room_manager.leave_room(room, self.username)
            self.current_room = None
            self.state = "AUTHENTICATED"
            self.server.broadcast_room(
                room,
                {"type": "USER_LEFT", "room": room, "username": self.username},
            )

    def _leave_room(self, data):
        if not self._require_authenticated():
            return True
        if not self.current_room:
            self.send(error_message(ERROR_CODES["NOT_IN_ROOM"], "No pertenece a ninguna sala"))
            return True
        room = self.current_room
        self._leave_room_silently()
        self.send(success_message("Salió de la sala", {"name": room}))
        return True

    def _message(self, data):
        if self.state != "IN_ROOM" or not self.current_room:
            self.send(error_message(ERROR_CODES["NOT_IN_ROOM"], "Debe entrar a una sala"))
            return True
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            self.send(error_message(ERROR_CODES["INVALID_MESSAGE"], "Mensaje vacío"))
            return True
        if len(text) > MAX_MESSAGE_LENGTH:
            self.send(error_message(ERROR_CODES["INVALID_MESSAGE"], "Mensaje demasiado largo"))
            return True
        self.server.broadcast_room(
            self.current_room,
            {
                "type": "MESSAGE",
                "room": self.current_room,
                "username": self.username,
                "text": text,
            },
        )
        return True

    def _quit(self, data):
        self.send(success_message("Desconexión solicitada"))
        return False
