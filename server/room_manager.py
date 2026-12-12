import threading


class RoomManager:
    def __init__(self):
        self._rooms = {}
        self._lock = threading.Lock()

    def list_rooms(self):
        with self._lock:
            return sorted(
                [
                    {"name": name, "members": len(members)}
                    for name, members in self._rooms.items()
                ],
                key=lambda room: room["name"],
            )

    def create_room(self, name):
        if not isinstance(name, str) or not name.strip():
            return False
        name = name.strip()
        with self._lock:
            if name in self._rooms:
                return False
            self._rooms[name] = set()
            return True

    def room_exists(self, name):
        with self._lock:
            return name in self._rooms

    def join_room(self, name, username):
        with self._lock:
            members = self._rooms.get(name)
            if members is None:
                return "missing"
            if username in members:
                return "already"
            members.add(username)
            return "joined"

    def leave_room(self, name, username):
        with self._lock:
            members = self._rooms.get(name)
            if members is None or username not in members:
                return False
            members.remove(username)
            return True

    def get_members(self, name):
        with self._lock:
            return set(self._rooms.get(name, set()))
