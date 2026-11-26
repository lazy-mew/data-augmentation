import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
STORAGE = Path(os.getenv("DA_STORAGE", BASE_DIR / "storage"))
UPLOADS = STORAGE / "uploads"
OUTPUTS = STORAGE / "outputs"
THUMBS = STORAGE / "thumbs"
EXPORTS = STORAGE / "exports"
DB_PATH = STORAGE / "app.db"
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

# Tài khoản mẫu (fake login) - đổi bằng biến môi trường DA_USER / DA_PASS
DEMO_USER = os.getenv("DA_USER", "demo")
DEMO_PASS = os.getenv("DA_PASS", "demo123")
SECRET = os.getenv("DA_SECRET") or secrets.token_hex(16)
TOKEN_TTL = 12 * 3600

# Giới hạn (quy mô ~1GB)
MAX_IMAGE_BYTES = 40 * 1024 * 1024          # 1 ảnh
MAX_TEXT_FILE_BYTES = 1536 * 1024 * 1024    # 1 file text
MAX_ZIP_UNCOMPRESSED = 4 * 1024 ** 3        # tổng dung lượng giải nén 1 zip
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
TEXT_EXTS = {".txt", ".csv", ".json", ".jsonl"}
TEXT_COLUMN_HINTS = ["text", "sentence", "content", "review", "comment", "van_ban", "noi_dung"]


def ensure_dirs() -> None:
    for d in (UPLOADS, OUTPUTS, THUMBS, EXPORTS):
        d.mkdir(parents=True, exist_ok=True)
