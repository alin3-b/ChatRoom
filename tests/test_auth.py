import tempfile
import unittest
from datetime import datetime as RealDateTime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from ChatRoom.server.auth import AuthManager
from ChatRoom.server.config import PBKDF2_ITERATIONS, LOGIN_LOCK_SECONDS
from ChatRoom.server.database import Database
from ChatRoom.server.security import verify_dummy_password


class AuthTests(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.database = Database(Path(temporary_directory.name) / "test.db")
        self.auth = AuthManager(self.database)

    def test_registration_and_login(self):
        registered, _ = self.auth.register("aline", "contraseñaSegura")
        self.assertTrue(registered)
        valid, _, user = self.auth.login("aline", "contraseñaSegura")
        self.assertTrue(valid)
        self.assertEqual(user["username"], "aline")

    def test_duplicate_user(self):
        self.assertTrue(self.auth.register("aline", "contraseñaSegura")[0])
        registered, _ = self.auth.register("aline", "otraClaveSegura")
        self.assertFalse(registered)

    def test_wrong_password_and_temporary_lock(self):
        self.auth.register("aline", "contraseñaSegura")
        for _ in range(5):
            valid, message, _ = self.auth.login("aline", "incorrecta")
            self.assertFalse(valid)
        self.assertEqual(message, "Límite de intentos alcanzado")
        valid, message, _ = self.auth.login("aline", "contraseñaSegura")
        self.assertFalse(valid)
        self.assertIn("bloqueada", message)

    def test_unknown_user_performs_dummy_pbkdf2(self):
        with patch("ChatRoom.server.auth.verify_dummy_password") as verify_dummy:
            valid, _, status = self.auth.login("missing", "incorrecta")

        self.assertFalse(valid)
        self.assertIsNone(status)
        verify_dummy.assert_called_once_with("incorrecta", PBKDF2_ITERATIONS)

    def test_dummy_verification_uses_pbkdf2_parameters(self):
        with patch(
            "ChatRoom.server.security.hashlib.pbkdf2_hmac",
            return_value=b"x" * 32,
        ) as derive:
            result = verify_dummy_password("incorrecta", PBKDF2_ITERATIONS)

        self.assertFalse(result)
        algorithm, password, salt, iterations = derive.call_args.args
        self.assertEqual(algorithm, "sha256")
        self.assertEqual(password, b"incorrecta")
        self.assertEqual(len(salt), 16)
        self.assertEqual(iterations, PBKDF2_ITERATIONS)

    def test_locked_user_still_performs_password_verification(self):
        self.auth.register("aline", "contraseñaSegura")
        user = self.database.get_user("aline")
        locked_until = (
            RealDateTime.now(timezone.utc) + timedelta(seconds=LOGIN_LOCK_SECONDS)
        ).isoformat()
        self.database.update_failed_attempts("aline", 5, locked_until)

        with patch("ChatRoom.server.auth.verify_password") as verify:
            valid, message, status = self.auth.login("aline", "incorrecta")

        self.assertFalse(valid)
        self.assertIn("bloqueada", message)
        self.assertEqual(status, "locked")
        verify.assert_called_once_with(
            "incorrecta",
            user["salt"],
            user["password_hash"],
            user["iterations"],
        )

    def test_expired_lock_resets_failed_attempt_counter(self):
        self.auth.register("aline", "contraseñaSegura")
        current_time = [RealDateTime(2026, 12, 12, tzinfo=timezone.utc)]

        class FakeDateTime:
            @staticmethod
            def now(tz=None):
                return current_time[0]

            @staticmethod
            def fromisoformat(value):
                return RealDateTime.fromisoformat(value)

        with patch("ChatRoom.server.auth.datetime", FakeDateTime):
            for _ in range(5):
                valid, _, status = self.auth.login("aline", "incorrecta")
                self.assertFalse(valid)
            self.assertEqual(status, "locked")

            current_time[0] += timedelta(seconds=59)
            valid, _, _ = self.auth.login("aline", "contraseñaSegura")
            self.assertFalse(valid)
            self.assertEqual(
                self.database.get_user("aline")["failed_attempts"],
                5,
            )

            current_time[0] += timedelta(seconds=1)
            valid, _, status = self.auth.login("aline", "incorrecta")
            self.assertFalse(valid)
            self.assertIsNone(status)
            self.assertEqual(
                self.database.get_user("aline")["failed_attempts"],
                1,
            )
            self.assertIsNone(self.database.get_user("aline")["locked_until"])

            for _ in range(4):
                valid, _, status = self.auth.login("aline", "incorrecta")
                self.assertFalse(valid)
            self.assertEqual(status, "locked")

            current_time[0] += timedelta(seconds=60)
            valid, _, _ = self.auth.login("aline", "contraseñaSegura")
            self.assertTrue(valid)
            user = self.database.get_user("aline")
            self.assertEqual(user["failed_attempts"], 0)
            self.assertIsNone(user["locked_until"])

    def test_username_and_password_validation(self):
        self.assertFalse(self.auth.validate_username("x"))
        self.assertFalse(self.auth.validate_username("nombre con espacios"))
        self.assertTrue(self.auth.validate_username("aline_1"))
        self.assertFalse(self.auth.validate_password("short"))

    def test_username_length_boundaries(self):
        self.assertFalse(self.auth.validate_username("ab"))
        self.assertTrue(self.auth.validate_username("abc"))
        self.assertTrue(self.auth.validate_username("a" * 20))
        self.assertFalse(self.auth.validate_username("a" * 21))

    def test_password_length_boundaries(self):
        self.assertFalse(self.auth.validate_password("a" * 7))
        self.assertTrue(self.auth.validate_password("a" * 8))
        self.assertTrue(self.auth.validate_password("a" * 64))
        self.assertFalse(self.auth.validate_password("a" * 65))
        self.assertTrue(self.auth.register("exact8", "a" * 8)[0])
