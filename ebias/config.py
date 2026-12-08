import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CSV_DIR = Path(os.getenv("EBIAS_CSV_DIR") or BASE_DIR / "data" / "csv")
BACKUP_DIR = CSV_DIR / "_backups"
CURRENCY = os.getenv("EBIAS_CURRENCY", "INR")
ADMIN_PASSWORD = os.getenv("EBIAS_ADMIN_PASSWORD", "")
MAX_EDIT_ROWS = 5000          # largest file editable inside the browser
KEEP_BACKUPS = 20             # backups kept per CSV file

SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").strip().lower() == "true"

