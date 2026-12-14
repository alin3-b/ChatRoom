from datetime import datetime, timedelta, timezone

from .config import (
    MAX_LOGIN_ATTEMPTS,
    LOGIN_LOCK_SECONDS,
    PBKDF2_ITERATIONS,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from .security import hash_password, verify_dummy_password, verify_password


class AuthManager:
    def __init__(self, database):
        self.database = database

    def validate_username(self, username):
        return (
            isinstance(username, str)
            and USERNAME_MIN_LENGTH <= len(username) <= USERNAME_MAX_LENGTH
            and username.isascii()
            and username.replace("_", "").replace("-", "").isalnum()
        )

    def validate_password(self, password):
        return (
            isinstance(password, str)
            and PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH
        )

    def register(self, username, password):
        if not self.validate_username(username):
            return False, "Nombre de usuario inválido"
        if not self.validate_password(password):
            return False, "Contraseña inválida"

        password_hash, salt = hash_password(password, PBKDF2_ITERATIONS)
        if not self.database.create_user(
            username, password_hash, salt, PBKDF2_ITERATIONS
        ):
            return False, "Usuario ya registrado"
        return True, "Usuario registrado correctamente"

    def login(self, username, password):
        user = self.database.get_user(username)
        if not user:
            verify_dummy_password(password, PBKDF2_ITERATIONS)
            return False, "Credenciales incorrectas", None

        now = datetime.now(timezone.utc)
        locked_until = user["locked_until"]
        if locked_until:
            try:
                lock_time = datetime.fromisoformat(locked_until)
                if lock_time.tzinfo is None:
                    lock_time = lock_time.replace(tzinfo=timezone.utc)
                if lock_time > now:
                    verify_password(
                        password,
                        user["salt"],
                        user["password_hash"],
                        user["iterations"],
                    )
                    return False, "Cuenta bloqueada temporalmente", "locked"
            except ValueError:
                lock_time = now

            if lock_time <= now:
                self.database.reset_failed_attempts(username)
                user["failed_attempts"] = 0
                user["locked_until"] = None

        valid = verify_password(
            password,
            user["salt"],
            user["password_hash"],
            user["iterations"],
        )
        if not valid:
            attempts = int(user["failed_attempts"]) + 1
            lock_until = None
            if attempts >= MAX_LOGIN_ATTEMPTS:
                lock_until = (now + timedelta(seconds=LOGIN_LOCK_SECONDS)).isoformat()
            self.database.update_failed_attempts(username, attempts, lock_until)
            if lock_until:
                return False, "Límite de intentos alcanzado", "locked"
            return False, "Credenciales incorrectas", None

        self.database.reset_failed_attempts(username)
        return True, "Inicio de sesión correcto", user

    def verify_unavailable_login(self, username, password):
        user = self.database.get_user(username)
        if user:
            verify_password(
                password,
                user["salt"],
                user["password_hash"],
                user["iterations"],
            )
        else:
            verify_dummy_password(password, PBKDF2_ITERATIONS)
