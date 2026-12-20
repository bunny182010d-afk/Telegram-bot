"""
plugins/filters_plugin.py
/filter <word>  -> kisi bhi message (text / photo / video / sticker / gif / doc) ko save karta hai
/wipe <word>    -> us word ka filter hata deta hai
/filters        -> is group ke saare filters ki list

Jab bhi koi member "hi" / "Hi" / "hi there" likhta hai (capital/small koi farak nahi),
bot wo saved cheez us message ke reply me bhejta hai aur likhne wale ko TAG karta hai.
Symbols ka koi chakkar nahi — sirf poora word match hota hai.
"""

import logging
import time

from pyrogram import Client, filters

import config
from database import DB
from utils import has_right, mention, now_str, send_log, word_in_text

logger = logging.getLogger(__name__)

_cache: dict = {}          # chat_id -> (ts, [rows])
CACHE_TTL = 45

MEDIA_TYPES = ("photo", "video", "animation", "sticker", "document",
               "audio", "voice", "video_note", "contact", "location", "venue", "poll")


def _storage_chat(chat_id):
    return getattr(config, "STORAGE_CHAT_ID", 0) or getattr(config, "LOG_CHANNEL_ID", 0) or chat_id


def detect_type(message) -> str:
    if message.text:
        return "text"
    for kind in MEDIA_TYPES:
        if getattr(message, kind, None):
            return kind
    return "unknown"


def invalidate(chat_id):
    _cache.pop(chat_id, None)


async def get_filters(chat_id):
    hit = _cache.get(chat_id)
    now = time.time()
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    rows = await DB.list_filters(chat_id)
    rows = [dict(r) for r in rows]
    _cache[chat_id] = (now, rows)
    return rows


# ==========================================================
# /filter
# ==========================================================
@Client.on_message(filters.group & filters.command(["filter", "addfilter"]), group=0)
async def save_filter(client: Client, message):
    if not await has_right(client, message.chat.id, message.from_user.id, "can_delete_messages") \
            and not await has_right(client, message.chat.id, message.from_user.id, "can_change_info"):
        await message.reply_text("🛡 Sirf admins filter set kar sakte hain.")
        return

    if not message.reply_to_message:
        await message.reply_text(
            "❗ Usage: kisi message pe reply karke likho\n"
            "<code>/filter hi</code>\n\n"
            "Wo message (text / sticker / photo / video / gif / document) save ho jayega."
        )
        return

    if len(message.command) < 2:
        await message.reply_text("❗ Word bhi likho, jaise: <code>/filter hi</code>")
        return

    trigger = " ".join(message.command[1:]).strip().lower()
    replied = message.reply_to_message
    msg_type = detect_type(replied)

    if msg_type == "unknown":
        await message.reply_text("❗ Is message ko save nahi kar sakta (unsupported type).")
        return

    storage = _storage_chat(message.chat.id)
    file_chat_id = None
    file_msg_id = None
    caption = None
    text_content = None

    try:
        if msg_type == "text":
            text_content = replied.text.html if replied.text else None
        else:
            caption = replied.caption.html if replied.caption else None
            if storage == message.chat.id:
                file_chat_id = message.chat.id
                file_msg_id = replied.id
            else:
                stored = await client.copy_message(
                    chat_id=storage,
                    from_chat_id=message.chat.id,
                    message_id=replied.id,
                )
                file_chat_id = stored.chat.id
                file_msg_id = stored.id
    except Exception:
        logger.exception("filter save failed")
        await message.reply_text(
            "❗ Save nahi ho paya. Bot ko log channel me admin banao ya seedha group me reply karke try karo."
        )
        return

    await DB.set_filter(
        chat_id=message.chat.id,
        trigger=trigger,
        file_chat_id=file_chat_id,
        file_msg_id=file_msg_id,
        msg_type=msg_type,
        caption=caption,
        text_content=text_content,
        created_by=message.from_user.id,
    )
    invalidate(message.chat.id)

    await message.reply_text(
        f"✅ <b>Filter saved</b>\n\n"
        f"<b>Word:</b> <code>{trigger}</code>\n"
        f"<b>Type:</b> {msg_type}\n\n"
        f"Ab koi bhi yeh word likhega to yeh message reply me jayega.",
        reply_to_message_id=replied.id,
    )
    await send_log(
        client,
        "➕ <b>FILTER ADDED</b>\n\n"
        f"👥 <b>Group:</b> {message.chat.title}\n"
        f"🔤 <b>Word:</b> <code>{trigger}</code>\n"
        f"📦 <b>Type:</b> {msg_type}\n"
        f"🛡 <b>By:</b> {mention(message.from_user)} (<code>{message.from_user.id}</code>)\n"
        f"🕒 <b>Time:</b> {now_str()}",
    )


# ==========================================================
# /wipe
# ==========================================================
@Client.on_message(filters.group & filters.command(["wipe", "delfilter"]), group=0)
async def wipe_filter(client: Client, message):
    if not await has_right(client, message.chat.id, message.from_user.id, "can_delete_messages") \
            and not await has_right(client, message.chat.id, message.from_user.id, "can_change_info"):
        await message.reply_text("🛡 Sirf admins filter hata sakte hain.")
        return

    if len(message.command) < 2:
        await message.reply_text("❗ Usage: <code>/wipe hi</code>")
        return

    trigger = " ".join(message.command[1:]).strip().lower()
    ok = await DB.delete_filter(message.chat.id, trigger)
    invalidate(message.chat.id)

    if ok:
        await message.reply_text(f"🗑 Filter hata diya: <code>{trigger}</code>")
        await send_log(
            client,
            "➖ <b>FILTER REMOVED</b>\n\n"
            f"👥 <b>Group:</b> {message.chat.title}\n"
            f"🔤 <b>Word:</b> <code>{trigger}</code>\n"
            f"🛡 <b>By:</b> {mention(message.from_user)}\n"
            f"🕒 <b>Time:</b> {now_str()}",
        )
    else:
        await message.reply_text(f"❌ <code>{trigger}</code> naam ka koi filter nahi mila.")


# ==========================================================
# /filters
# ==========================================================
@Client.on_message(filters.group & filters.command(["filters", "filterlist"]), group=0)
async def list_filters(client: Client, message):
    rows = await get_filters(message.chat.id)
    if not rows:
        await message.reply_text("📭 Is group me koi filter nahi hai.")
        return

    lines = []
    for i, row in enumerate(rows[:60], start=1):
        lines.append(f"{i}. <code>{row['trigger']}</code> — {row['msg_type']}")
    more = "" if len(rows) <= 60 else f"\n\n… +{len(rows) - 60} more"
    await message.reply_text(
        f"<b>🔎 Filters ({len(rows)})</b>\n\n" + "\n".join(lines) + more
    )


# ==========================================================
# TRIGGER
# ==========================================================
@Client.on_message(filters.group & (filters.text | filters.caption), group=2)
async def filter_trigger(client: Client, message):
    if not message.from_user or message.from_user.is_self:
        return
    text = message.text or message.caption or ""
    if not text or text.startswith("/"):
        return

    rows = await get_filters(message.chat.id)
    if not rows:
        return

    match = None
    for row in rows:
        if word_in_text(text, row["trigger"]):
            match = row
            break
    if not match:
        return

    tag = mention(message.from_user)
    msg_type = match["msg_type"]

    try:
        if msg_type == "text":
            body = match.get("text_content") or ""
            await client.send_message(
                message.chat.id,
                f"{tag}\n\n{body}",
                reply_to_message_id=message.id,
                disable_web_page_preview=True,
            )
            return

        caption = match.get("caption")
        combined = f"{tag}\n{caption}" if caption else tag
        caption_supported = msg_type in ("photo", "video", "animation", "document", "audio", "voice")

        await client.copy_message(
            chat_id=message.chat.id,
            from_chat_id=match["file_chat_id"],
            message_id=match["file_msg_id"],
            reply_to_message_id=message.id,
            caption=combined if caption_supported else None,
        )
        if not caption_supported:
            await client.send_message(
                message.chat.id,
                combined,
                reply_to_message_id=message.id,
            )
    except Exception:
        logger.exception("filter trigger failed")
        try:
            await message.reply_text("⚠️ Saved message bhej nahi paya (delete ho gaya hoga).")
        except Exception:
            pass
