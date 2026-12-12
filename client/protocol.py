import json


def encode_message(message):
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"


def decode_message(raw):
    text = raw.decode("utf-8")
    message = json.loads(text)
    if not isinstance(message, dict) or "type" not in message:
        raise ValueError("Formato de mensaje inválido")
    return message
