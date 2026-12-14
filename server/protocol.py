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

ERROR_CATALOG = {
    100: {
        "error": "UNKNOWN_COMMAND",
        "message": "El comando solicitado no está reconocido.",
        "reason": "El servidor no implementa ese comando.",
        "details": [],
        "solution": "Revisa el nombre del comando y utiliza una operación disponible.",
    },
    101: {
        "error": "INVALID_CREDENTIALS",
        "message": (
            "No se pudo iniciar sesión. Las credenciales no son válidas o el "
            "acceso no está disponible temporalmente. Verifica tus datos e "
            "intenta nuevamente más tarde."
        ),
        "reason": "Las credenciales no son válidas o el acceso no está disponible temporalmente.",
        "details": [],
        "solution": "Verifica tus datos e inténtalo nuevamente más tarde.",
    },
    102: {
        "error": "USER_ALREADY_REGISTERED",
        "message": "Ese nombre de usuario ya está registrado.",
        "reason": "No se pueden registrar dos cuentas con el mismo nombre.",
        "details": [],
        "solution": "Elige otro nombre o inicia sesión con esa cuenta.",
    },
    103: {
        "error": "AUTHENTICATION_REQUIRED",
        "message": "Necesitas iniciar sesión para realizar esta operación.",
        "reason": "La operación está disponible únicamente para usuarios autenticados.",
        "details": [],
        "solution": "Inicia sesión y vuelve a intentarlo.",
    },
    104: {
        "error": "ROOM_NOT_FOUND",
        "message": "No se encontró la sala solicitada.",
        "reason": "El nombre no corresponde a una sala disponible.",
        "details": [],
        "solution": "Consulta la lista de salas o crea una sala nueva.",
    },
    105: {
        "error": "USER_ALREADY_CONNECTED",
        "message": "Ese usuario ya tiene una sesión activa.",
        "reason": "No se permiten dos conexiones autenticadas con el mismo usuario.",
        "details": [],
        "solution": "Cierra la otra sesión o espera a que se desconecte.",
    },
    106: {
        "error": "NOT_IN_ROOM",
        "message": "No estás dentro de una sala.",
        "reason": "Esta operación requiere pertenecer a la sala correspondiente.",
        "details": [],
        "solution": "Entra a una sala y vuelve a intentarlo.",
    },
    107: {
        "error": "LOGIN_ATTEMPTS_EXHAUSTED",
        "message": "Se agotaron los intentos de inicio de sesión.",
        "reason": "Se alcanzó el límite temporal de intentos fallidos.",
        "details": [],
        "solution": "Espera a que termine el bloqueo temporal antes de volver a intentarlo.",
    },
    108: {
        "error": "INVALID_MESSAGE",
        "message": "El mensaje no se puede enviar.",
        "reason": "El texto está vacío o supera el límite permitido.",
        "details": [],
        "solution": "Escribe un mensaje de entre 1 y 500 caracteres.",
    },
    109: {
        "error": "INVALID_FORMAT",
        "message": "El formato de la solicitud no es válido.",
        "reason": "El servidor esperaba un objeto JSON válido en una línea.",
        "details": [],
        "solution": "Envía un objeto JSON UTF-8 terminado en un salto de línea.",
    },
    110: {
        "error": "INVALID_INPUT",
        "message": "Uno o más datos no cumplen los requisitos.",
        "reason": "Falta un dato o su valor está fuera de los límites permitidos.",
        "details": [],
        "solution": "Corrige los campos indicados e inténtalo nuevamente.",
    },
    111: {
        "error": "ALREADY_IN_ROOM",
        "message": "Ya estás dentro de una sala.",
        "reason": "ChatRoom permite pertenecer a una sola sala a la vez.",
        "details": [],
        "solution": "Sal de la sala actual antes de entrar a otra.",
    },
    112: {
        "error": "ALREADY_AUTHENTICATED",
        "message": "Ya tienes una sesión iniciada.",
        "reason": "Esta operación solo está disponible antes del login o después del logout.",
        "details": [],
        "solution": "Cierra la sesión actual antes de volver a autenticarte.",
    },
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


def error_message(
    code,
    message=None,
    *,
    error=None,
    reason=None,
    details=None,
    solution=None,
):
    template = ERROR_CATALOG.get(code, ERROR_CATALOG[110])
    return {
        "type": "ERROR",
        "code": code,
        "error": error or template["error"],
        "message": message if message is not None else template["message"],
        "reason": reason if reason is not None else template["reason"],
        "details": list(template["details"] if details is None else details),
        "solution": solution if solution is not None else template["solution"],
    }


def server_notice(message):
    return {"type": "SERVER_NOTICE", "message": message}
