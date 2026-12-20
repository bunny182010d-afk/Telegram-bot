"""
config.py
Sab settings yahin. Bot chalane se pehle niche wali values bhar do.
Koi .env nahi chahiye, koi extra file nahi chahiye.
"""

import os

# ==========================================================
# 1) BOT CREDENTIALS  (my.telegram.org -> API development tools)
# ==========================================================
API_ID = int(os.environ.get("API_ID", "0") or 0)
API_HASH = os.environ.get("API_HASH", "YOUR_API_HASH")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN")

# Bot ka username (bina @). Agar khali chhodo to bot khud detect kar lega.
BOT_USERNAME = "epic_india_bot"

# ==========================================================
# 2) CHATS
# ==========================================================
# Log channel (bot ko wahan admin hona chahiye). -100xxxxxxxxxx
LOG_CHANNEL_ID = int(os.environ.get("LOG_CHANNEL_ID", "0") or 0)

# Filters/sticker saver ke liye storage chat.
# 0 rakho to LOG_CHANNEL_ID use hoga (recommended).
STORAGE_CHAT_ID = 0

# Main group (@epic_india ka numeric id). DM se /lock karne pe word isi group pe lagega.
MAIN_CHAT_ID = int(os.environ.get("MAIN_CHAT_ID", "0") or 0)

# Owner (tu). Owner ko har group me full rights maana jayega.
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)

# ==========================================================
# 3) LIMITS
# ==========================================================
WARN_LIMIT = 3              # 3 warns = ban
FLOOD_LIMIT = 5             # 5 messages ...
FLOOD_WINDOW = 10           # ... 10 seconds me
MAX_MESSAGE_LENGTH = 3000   # isse lamba message = flood warn

# Night lock (media/gif/sticker/document) - 24:00 se 05:00 tak, IST
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 5
NIGHT_NOTICE_DELETE_AFTER = 10   # notice kitne second baad khud delete ho

# Banned / muted user ko DM kitni der me ek baar (seconds)
DM_NOTIFY_COOLDOWN = 3600

# ==========================================================
# 4) BRANDING
# ==========================================================
TIMEZONE = "Asia/Kolkata"
MAIN_GROUP_USERNAME = "@epic_india"
CHANNEL_URL = "https://t.me/epic_india"
SUPPORT_USERNAME = "@E_admi_n"
# Railway volume mount path set karo (e.g. DATA_DIR=/data) taaki redeploy pe data na jaye.
DATA_DIR = os.environ.get("DATA_DIR", "")
DB_PATH = os.path.join(DATA_DIR, "epic_bot.db") if DATA_DIR else "epic_bot.db"
STORE_PATH = os.path.join(DATA_DIR, "store.json") if DATA_DIR else ""

# ==========================================================
# 5) TEXTS
# ==========================================================
RULES_TEXT = (
    "1. Respect every member. No abuse, no fights.\n"
    "2. No links, no promotion, no spam.\n"
    "3. No banned words. 3 warnings = ban.\n"
    "4. 12 AM - 5 AM: no media, GIF, sticker or document.\n"
    "5. Follow admin instructions.\n\n"
    f"Questions? Contact {SUPPORT_USERNAME}"
)

WELCOME_TEXT = (
    "𝒲𝑒𝓁𝒸𝑜𝓂𝑒 {mention} ✨\n\n"
    "𝐻𝑎𝑣𝑒 𝑎 𝑔𝑟𝑒𝑎𝑡 𝑗𝑜𝑢𝑟𝑛𝑒𝑦 𝑎ℎ𝑒𝑎𝑑, 𝑟𝑒𝑎𝑑 𝑝𝑖𝑛𝑛𝑒𝑑 𝑚𝑒𝑠𝑠𝑎𝑔𝑒 𝑜𝑛𝑐𝑒 😊\n\n"
    "स्वागत है आपका, पिन किए गए संदेश को एक बार पढ़ें 😊"
)

GOODBYE_TEXT = (
    "𝐆𝐨𝐨𝐝𝐛𝐲𝐞 {mention} 👋\n\n"
    "𝐖𝐞 𝐰𝐢𝐥𝐥 𝐦𝐢𝐬𝐬 𝐲𝐨𝐮, 𝐡𝐚𝐯𝐞 𝐚 𝐠𝐫𝐞𝐚𝐭 𝐣𝐨𝐮𝐫𝐧𝐞𝐲 𝐚𝐡𝐞𝐚𝐝 😊\n\n"
    "अलविदा, आपकी यात्रा मंगलमय हो 😊"
)
