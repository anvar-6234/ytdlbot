import os


def _int_list(value: str) -> set[int]:
    return {int(x) for x in value.replace(" ", "").split(",") if x}


BOT_TOKEN = os.environ["BOT_TOKEN"]
# MTProto orqali 2 GB gacha fayl yuborish uchun (my.telegram.org dan olinadi)
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]

OWNER = int(os.environ["OWNER"])
# Vergul bilan ajratilgan ID'lar. Bo'sh qoldirilsa — faqat OWNER ishlata oladi.
ALLOWED_USERS = _int_list(os.getenv("ALLOWED_USERS", ""))
# "1" bo'lsa, hamma foydalanishi mumkin
PUBLIC_MODE = os.getenv("PUBLIC_MODE", "0") == "1"

DATA_DIR = os.getenv("DATA_DIR", "/data")
DOWNLOAD_DIR = os.path.join(DATA_DIR, "downloads")
DB_PATH = os.path.join(DATA_DIR, "bot.db")

MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE_MB", "2000")) * 1024 * 1024
PLAYLIST_LIMIT = int(os.getenv("PLAYLIST_LIMIT", "25"))
# Bir vaqtda nechta yuklash ishlashi mumkin
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "2"))
# Ixtiyoriy: YouTube cheklovlarini chetlab o'tish uchun cookies.txt yo'li
COOKIES_FILE = os.getenv("COOKIES_FILE", "")
PROXY = os.getenv("PROXY", "")
