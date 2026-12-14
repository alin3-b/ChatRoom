import queue
import socket
import ssl
import threading

from .config import (
    MAX_FRAME_BYTES,
    MAX_MESSAGE_LENGTH,
    MAX_PENDING_MESSAGES,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
)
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
                    self.send(error_message(
                        ERROR_CODES["BAD_FORMAT"],
                        reason="La trama no contiene texto UTF-8 válido.",
                        details=["La solicitud no pudo decodificarse."],
                    ))
                except ValueError as error:
                    self.send(error_message(
                        ERROR_CODES["BAD_FORMAT"],
                        reason="La trama no es un objeto JSON válido.",
                        details=[str(error)],
                    ))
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
            self.send(error_message(
                ERROR_CODES["BAD_FORMAT"],
                reason="El servidor esperaba una solicitud con type=COMMAND.",
            ))
            return True

        command = message.get("command")
        data = message.get("data")
        if not isinstance(command, str) or not isinstance(data, dict):
            self.send(error_message(
                ERROR_CODES["BAD_FORMAT"],
                reason="El campo command debe ser texto y data debe ser un objeto JSON.",
            ))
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
            self.send(error_message(
                ERROR_CODES["UNKNOWN_COMMAND"],
                details=[f"Comando recibido: {command}"],
            ))
            return True
        return handler(data)

    def _require_authenticated(self):
        if self.state not in ("AUTHENTICATED", "IN_ROOM"):
            self.send(error_message(ERROR_CODES["NOT_AUTHENTICATED"]))
            return False
        return True

    def _register(self, data):
        if self.state != "CONNECTED":
            self.send(error_message(ERROR_CODES["ALREADY_AUTHENTICATED"]))
            return True
        username = data.get("username")
        password = data.get("password")

        if not self.auth_manager.validate_username(username):
            if not isinstance(username, str) or not username:
                reason = "El nombre de usuario es obligatorio y no puede estar vacío."
            elif len(username) < USERNAME_MIN_LENGTH:
                reason = (
                    f"El nombre tiene {len(username)} caracteres; "
                    f"el mínimo es {USERNAME_MIN_LENGTH}."
                )
            elif len(username) > USERNAME_MAX_LENGTH:
                reason = (
                    f"El nombre tiene {len(username)} caracteres; "
                    f"el máximo es {USERNAME_MAX_LENGTH}."
                )
            else:
                reason = "El nombre contiene caracteres no permitidos."
            details = [
                f"Longitud permitida: {USERNAME_MIN_LENGTH} a {USERNAME_MAX_LENGTH} caracteres.",
                "Usa únicamente letras ASCII, números, guion (-) o guion bajo (_).",
            ]
            if isinstance(username, str):
                details.append(f"Longitud recibida: {len(username)} caracteres.")
            self.send(error_message(
                ERROR_CODES["INVALID_DATA"],
                error="INVALID_USERNAME",
                message="El nombre de usuario no cumple los requisitos.",
                reason=reason,
                details=details,
                solution="Corrige el nombre de usuario e inténtalo nuevamente.",
            ))
            return True

        if not self.auth_manager.validate_password(password):
            if not isinstance(password, str) or not password:
                reason = "La contraseña es obligatoria y no puede estar vacía."
            elif len(password) < PASSWORD_MIN_LENGTH:
                reason = (
                    f"La contraseña tiene {len(password)} caracteres; "
                    f"el mínimo es {PASSWORD_MIN_LENGTH}."
                )
            else:
                reason = (
                    f"La contraseña tiene {len(password)} caracteres; "
                    f"el máximo es {PASSWORD_MAX_LENGTH}."
                )
            details = [
                f"Debe contener entre {PASSWORD_MIN_LENGTH} y {PASSWORD_MAX_LENGTH} caracteres.",
            ]
            if isinstance(password, str):
                details.append(f"Longitud recibida: {len(password)} caracteres.")
            self.send(error_message(
                ERROR_CODES["INVALID_DATA"],
                error="INVALID_PASSWORD",
                message="La contraseña no cumple los requisitos.",
                reason=reason,
                details=details,
                solution="Corrige la contraseña e inténtalo nuevamente.",
            ))
            return True

        success, _ = self.auth_manager.register(username, password)
        if not success:
            self.send(error_message(ERROR_CODES["USER_EXISTS"]))
        else:
            self.send(success_message("Usuario registrado correctamente"))
        return True

    def _login(self, data):
        if self.state != "CONNECTED":
            self.send(error_message(ERROR_CODES["ALREADY_AUTHENTICATED"]))
            return True
        username = data.get("username")
        password = data.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            self.send(error_message(
                ERROR_CODES["BAD_FORMAT"],
                reason="Los campos username y password deben ser texto.",
            ))
            return True
        if not self.server.reserve_username(username, self):
            self.auth_manager.verify_unavailable_login(username, password)
            self.send(error_message(ERROR_CODES["BAD_CREDENTIALS"]))
            return True

        success, message, _status = self.auth_manager.login(username, password)
        if not success:
            self.server.release_username(username, self)
            self.send(error_message(ERROR_CODES["BAD_CREDENTIALS"]))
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
            self.send(error_message(
                ERROR_CODES["INVALID_DATA"],
                error="INVALID_ROOM_NAME",
                message="No se pudo crear la sala.",
                reason="El nombre está vacío, no es texto o ya está en uso.",
                details=[],
                solution="Elige un nombre de sala válido y no utilizado.",
            ))
            return True
        self.send(success_message("Sala creada", {"name": name.strip()}))
        return True

    def _join_room(self, data):
        if not self._require_authenticated():
            return True
        name = data.get("name")
        if not isinstance(name, str):
            self.send(error_message(
                ERROR_CODES["BAD_FORMAT"],
                reason="El campo name debe contener texto.",
            ))
            return True
        if self.current_room:
            self.send(error_message(ERROR_CODES["ALREADY_IN_ROOM"]))
            return True
        result = self.room_manager.join_room(name, self.username)
        if result == "missing":
            self.send(error_message(
                ERROR_CODES["ROOM_NOT_FOUND"],
                details=[f"Sala solicitada: {name}"],
            ))
        elif result == "already":
            self.send(error_message(ERROR_CODES["ALREADY_IN_ROOM"]))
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
            self.send(error_message(ERROR_CODES["NOT_IN_ROOM"]))
            return True
        room = self.current_room
        self._leave_room_silently()
        self.send(success_message("Salió de la sala", {"name": room}))
        return True

    def _message(self, data):
        if self.state != "IN_ROOM" or not self.current_room:
            self.send(error_message(ERROR_CODES["NOT_IN_ROOM"]))
            return True
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            details = [f"Longitud máxima permitida: {MAX_MESSAGE_LENGTH} caracteres."]
            if isinstance(text, str):
                details.append(f"Longitud recibida: {len(text)} caracteres.")
                reason = "No se puede enviar texto vacío o compuesto solo por espacios."
                error_name = "EMPTY_MESSAGE"
                message = "El mensaje está vacío."
                solution = "Escribe el contenido del mensaje antes de enviarlo."
            else:
                reason = "El campo text debe contener una cadena de caracteres."
                error_name = "INVALID_MESSAGE_TYPE"
                message = "El texto del mensaje no tiene un formato válido."
                solution = "Envía el mensaje como texto e inténtalo nuevamente."
            self.send(error_message(
                ERROR_CODES["INVALID_MESSAGE"],
                error=error_name,
                message=message,
                reason=reason,
                details=details,
                solution=solution,
            ))
            return True
        if len(text) > MAX_MESSAGE_LENGTH:
            self.send(error_message(
                ERROR_CODES["INVALID_MESSAGE"],
                error="MESSAGE_TOO_LONG",
                message="El mensaje supera el límite permitido.",
                reason=f"El mensaje contiene {len(text)} caracteres.",
                details=[
                    f"Límite permitido: {MAX_MESSAGE_LENGTH} caracteres.",
                    f"Longitud de tu mensaje: {len(text)} caracteres.",
                ],
                solution="Acorta el mensaje e inténtalo nuevamente.",
            ))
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
