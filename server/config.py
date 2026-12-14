import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = Path(os.getenv("CHATROOM_DB", str(BASE_DIR / "database" / "chatroom.db")))
SERVER_HOST = os.getenv("CHATROOM_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("CHATROOM_PORT", "5000"))
CLIENT_HOST = os.getenv("CHATROOM_SERVER", "127.0.0.1")

PBKDF2_ITERATIONS = int(os.getenv("CHATROOM_PBKDF2_ITERATIONS", "600000"))
MAX_LOGIN_ATTEMPTS = int(os.getenv("CHATROOM_MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_LOCK_SECONDS = int(os.getenv("CHATROOM_LOGIN_LOCK_SECONDS", "60"))
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64
MAX_MESSAGE_LENGTH = 500
SOCKET_TIMEOUT_SECONDS = 30
MAX_FRAME_BYTES = 64 * 1024
MAX_PENDING_MESSAGES = 256

TLS_ENABLED = os.getenv("CHATROOM_TLS", "0") == "1"
CERTIFICATE_PATH = Path(os.getenv("CHATROOM_CERT", str(BASE_DIR / "certificates" / "server.crt")))
PRIVATE_KEY_PATH = Path(os.getenv("CHATROOM_KEY", str(BASE_DIR / "certificates" / "server.key")))
