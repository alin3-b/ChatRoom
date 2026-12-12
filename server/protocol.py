import json


ERROR_CODES = {
    "UNKNOWN_COMMAND": 100,
    "BAD_CREDENTIALS": 101,
    "USER_EXISTS": 102,
    "NOT_AUTHENTICATED": 103,
    "ROOM_NOT_FOUND": 104,
    "ALREADY_CONNECTED": 105,
    "NOT_IN_ROOM": 106,
    "LOGIN_LOCKED": 107,
    "INVALID_MESSAGE": 108,
    "BAD_FORMAT": 109,
    "INVALID_DATA": 110,
    "ALREADY_IN_ROOM": 111,
    "ALREADY_AUTHENTICATED": 112,
}


def encode_message(message):
    payload = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return payload + b"\n"


def decode_message(raw):
    if not isinstance(raw, bytes):
        raise ValueError("El mensaje debe ser bytes")
    if len(raw) > 65536:
        raise ValueError("Mensaje demasiado grande")
    text = raw.decode("utf-8")
    if not text.strip():
        raise ValueError("Mensaje vacío")
    message = json.loads(text)
    if not isinstance(message, dict):
        raise ValueError("El mensaje debe ser un objeto JSON")
    if "type" not in message:
        raise ValueError("Falta el campo type")
    return message


def command_message(command, data=None):
    return {"type": "COMMAND", "command": command, "data": data or {}}


def success_message(message, data=None):
    return {"type": "SUCCESS", "message": message, "data": data or {}}


def error_message(code, message):
    return {"type": "ERROR", "code": code, "message": message}


def server_notice(message):
    return {"type": "SERVER_NOTICE", "message": message}
