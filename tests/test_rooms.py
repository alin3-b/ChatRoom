import unittest

from ChatRoom.server.room_manager import RoomManager


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.rooms = RoomManager()

    def test_create_join_leave(self):
        self.assertTrue(self.rooms.create_room("general"))
        self.assertFalse(self.rooms.create_room("general"))
        self.assertEqual(self.rooms.join_room("general", "aline"), "joined")
        self.assertEqual(self.rooms.join_room("general", "aline"), "already")
        self.assertTrue(self.rooms.leave_room("general", "aline"))
        self.assertFalse(self.rooms.leave_room("general", "aline"))

    def test_room_isolation(self):
        self.rooms.create_room("general")
        self.rooms.create_room("tech")
        self.rooms.join_room("general", "aline")
        self.rooms.join_room("tech", "juan")
        self.assertEqual(self.rooms.get_members("general"), {"aline"})
        self.assertEqual(self.rooms.get_members("tech"), {"juan"})

    def test_missing_room(self):
        self.assertEqual(self.rooms.join_room("inexistente", "aline"), "missing")
