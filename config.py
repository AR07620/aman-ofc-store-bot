import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "")
STORE_NAME = os.getenv("STORE_NAME", "KEYHIVE STORE")
DB_PATH = os.getenv("DB_PATH", "store.db")
