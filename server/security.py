import hashlib
import hmac
import secrets


_DUMMY_SALT = bytes.fromhex("6a7f2c91d4e8053b9c1a6f72e4b8035d")
_DUMMY_HASH = bytes(32)


def hash_password(password, iterations):
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    )
    return password_hash.hex(), salt


def verify_password(password, salt, password_hash, iterations):
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    ).hex()
    return hmac.compare_digest(candidate, password_hash)


def verify_dummy_password(password, iterations):
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), _DUMMY_SALT, iterations
    )
    return hmac.compare_digest(candidate, _DUMMY_HASH)
