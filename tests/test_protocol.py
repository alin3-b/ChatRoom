import unittest

from ChatRoom.client.protocol import decode_message as client_decode
from ChatRoom.client.protocol import encode_message
from ChatRoom.server.protocol import (
    ERROR_CODES,
    command_message,
    decode_message,
    error_message,
)


class ProtocolTests(unittest.TestCase):
    def test_json_lines_round_trip(self):
        original = command_message("LOGIN", {"username": "aline", "password": "12345678"})
        wire = encode_message(original)
        self.assertTrue(wire.endswith(b"\n"))
        self.assertEqual(decode_message(wire[:-1]), original)
        self.assertEqual(client_decode(wire[:-1]), original)

    def test_invalid_json_rejected(self):
        with self.assertRaises((ValueError, Exception)):
            decode_message(b"{")

    def test_error_codes_are_defined(self):
        self.assertEqual(ERROR_CODES["NOT_AUTHENTICATED"], 103)
        self.assertEqual(ERROR_CODES["BAD_FORMAT"], 109)

    def test_error_responses_include_actionable_fields(self):
        for code in ERROR_CODES.values():
            response = error_message(code)
            self.assertEqual(response["type"], "ERROR")
            self.assertEqual(response["code"], code)
            self.assertTrue(response["error"])
            self.assertTrue(response["message"])
            self.assertTrue(response["reason"])
            self.assertIsInstance(response["details"], list)
            self.assertTrue(response["solution"])
