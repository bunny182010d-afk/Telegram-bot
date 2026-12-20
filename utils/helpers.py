"""
utils/helpers.py
Chhote chhote helpers: time, mention, admin check, flood tracker, link detect,
locked-word match, log channel.
"""

import asyncio
import html
import logging
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pyrogram import enums
from pyrogram.types import Message

import config

logger = logging.getLogger(__name__)

IST = ZoneInfo(getattr(config, "TIMEZONE", "Asia/Kolkata"))


# ==========================================================
# TIME
# ==========================================================
def now_ist() -> datetime:
    return datetime.now(IST)


def now_str() -> str:
    """Full timestamp as used in logs."""
    return now_ist().strftime("%d %b %Y, %I:%M:%S %p (%A)")


def now_short() -> str:
    return now_ist().strftime("%d %b %Y, %I:%M %p")


def ist_hour() -> int:
    return now_ist().hour


def is_night_now() -> bool:
    """Night lock window (default 00:00 - 05:00 IST)."""
    start = int(getattr(config, "NIGHT_START_HOUR", 0))
    end = int(getattr(config, "NIGHT_END_HOUR", 5))
    if start == end:
        return False
    hour = ist_hour()
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def human_delta(ts) -> str:
    """epoch -> '3 days ago' type string."""
    if not ts:
        return "Unknown"
    try:
        dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
    except (TypeError, ValueError):
        return "Unknown"
    seconds = (datetime.now(timezone.utc) - dt).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} hours ago"
    return f"{int(seconds // 86400)} days ago"


# ==========================================================
# USERS / MENTIONS
# ==========================================================
def full_name(user) -> str:
    if user is None:
        return "Unknown"
    last = getattr(user, "last_name", None) or ""
    return f"{getattr(user, 'first_name', '') or 'User'} {last}".strip()


def mention(user) -> str:
    """HTML mention that always works (username ho ya na ho)."""
    name = html.escape(full_name(user))
    username = getattr(user, "username", None)
    if username:
        return f'<a href="https://t.me/{username}">{name}</a>'
    return f'<a href="tg://user?id={getattr(user, "id", 0)}">{name}</a>'


html_mention = mention  # alias


# ==========================================================
# ADMIN / RIGHTS
# ==========================================================
_member_cache: dict = {}


async def get_member(client, chat_id: int, user_id: int, ttl: int = 60):
    key = (chat_id, user_id)
    hit = _member_cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        member = await client.get_chat_member(chat_id, user_id)
    except Exception:
        member = None
    _member_cache[key] = (time.time(), member)
    return member


def invalidate_member(chat_id: int, user_id: int):
    _member_cache.pop((chat_id, user_id), None)


async def is_admin(client, chat_id: int, user_id: int) -> bool:
    if user_id and user_id == getattr(config, "OWNER_ID", 0):
        return True
    member = await get_member(client, chat_id, user_id)
    if not member:
        return False
    return member.status in (
        enums.ChatMemberStatus.OWNER,
        enums.ChatMemberStatus.ADMINISTRATOR,
    )


async def has_right(client, chat_id: int, user_id: int, right: str) -> bool:
    """right = 'can_pin_messages', 'can_restrict_members', etc."""
    if user_id and user_id == getattr(config, "OWNER_ID", 0):
        return True
    member = await get_member(client, chat_id, user_id)
    if not member:
        return False
    if member.status == enums.ChatMemberStatus.OWNER:
        return True
    if member.status != enums.ChatMemberStatus.ADMINISTRATOR:
        return False
    privileges = getattr(member, "privileges", None)
    if not privileges:
        return False
    return bool(getattr(privileges, right, False))


async def bot_has_right(client, chat_id: int, right: str) -> bool:
    me = await client.get_me()
    return await has_right(client, chat_id, me.id, right)


async def bot_username(client) -> str:
    cached = getattr(client, "_cached_username", None)
    if cached:
        return cached
    name = (getattr(config, "BOT_USERNAME", "") or "").lstrip("@")
    try:
        me = await client.get_me()
        if me and me.username:
            name = me.username
    except Exception:
        pass
    try:
        client._cached_username = name
    except Exception:
        pass
    return name


# ==========================================================
# FLOOD TRACKER
# ==========================================================
_flood: dict = {}


def flood_hit(chat_id: int, user_id: int, limit: int, window: int) -> bool:
    """True = user ne limit ke andar itni hi messages bhej di (warn do)."""
    key = (chat_id, user_id)
    now = time.time()
    stamps = _flood.setdefault(key, [])
    stamps[:] = [t for t in stamps if now - t <= window]
    stamps.append(now)
    if len(stamps) >= limit:
        stamps.clear()
        return True
    return False


def flood_reset(chat_id: int, user_id: int):
    _flood.pop((chat_id, user_id), None)


# ==========================================================
# TEXT DETECTION
# ==========================================================
_URL_RE = re.compile(
    r"(?i)("
    r"https?://\S+"
    r"|www\.\S+"
    r"|t\.me/\S+"
    r"|telegram\.me/\S+"
    r"|(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)"
    r"(?:com|net|org|in|io|co|me|xyz|info|biz|ru|uk|us|link|site|online|app|dev"
    r"|top|club|live|shop|store|tech|fun|pro|cc|tv|gg|vip|icu|pw|ly|to|ws)"
    r"(?:/\S*)?"
    r")"
)


def has_link(text: str) -> bool:
    if not text:
        return False
    return bool(_URL_RE.search(text))


def word_in_text(text: str, word: str) -> bool:
    """Whole-word, case-insensitive match. 'gay' match karega 'GAY' / 'gay!' par,
    par 'gaya' / 'gays' / 'gaylord' par nahi. Symbols ka koi normalization nahi."""
    if not text or not word:
        return False
    parts = [re.escape(part) for part in str(word).split()]   # multi-word phrase bhi chale
    if not parts:
        return False
    pattern = r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)"
    return re.search(pattern, text, re.IGNORECASE | re.UNICODE) is not None


NIGHT_MEDIA_ATTRS = ("photo", "video", "animation", "sticker", "document", "video_note",
                    "audio", "voice")


def media_kind(message: Message) -> str:
    for attr in NIGHT_MEDIA_ATTRS:
        if getattr(message, attr, None):
            return attr
    return ""


# ==========================================================
# LOG CHANNEL
# ==========================================================
async def send_log(client, text: str):
    channel = getattr(config, "LOG_CHANNEL_ID", 0)
    if not channel:
        return
    try:
        await client.send_message(channel, text, disable_web_page_preview=True)
    except Exception:
        logger.exception("Log channel send failed")


# ==========================================================
# MISC
# ==========================================================
async def auto_delete(message, seconds: int):
    await asyncio.sleep(max(1, int(seconds)))
    try:
        await message.delete()
    except Exception:
        pass


async def resolve_target(client, message: Message):
    """Reply ya /cmd <user_id|@username> [reason] se target nikalta hai.
    Returns (user, reason) or (None, '') if kuch nahi mila."""
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        reason = " ".join(message.command[1:]).strip()
        return target, reason

    args = message.command[1:]
    if not args:
        return None, ""
    raw = args[0]
    try:
        if raw.lstrip("-").isdigit():
            target = await client.get_users(int(raw))
        else:
            target = await client.get_users(raw)
    except Exception:
        return None, ""
    reason = " ".join(args[1:]).strip()
    return target, reason
