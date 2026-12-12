import tempfile
import unittest
from pathlib import Path

from ChatRoom.server.auth import AuthManager
from ChatRoom.server.database import Database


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

    def test_username_and_password_validation(self):
        self.assertFalse(self.auth.validate_username("x"))
        self.assertFalse(self.auth.validate_username("nombre con espacios"))
        self.assertTrue(self.auth.validate_username("aline_1"))
        self.assertFalse(self.auth.validate_password("short"))
