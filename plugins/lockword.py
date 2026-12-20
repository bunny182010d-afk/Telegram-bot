"""
plugins/lockword.py
/lock <word>     -> locked word (case-insensitive: GAY / Gay / gay — sab pakdega)
/unlock <word>   -> unlock
/locked          -> list

Group me: sirf admins.
Bot DM me: owner / MAIN_CHAT_ID ka admin.

Match sirf poore word pe hota hai aur symbols se koi lena-dena nahi:
  lock = "gay"
    "gay"    -> warn ✅
    "GAY!"   -> warn ✅
    "gaya"   -> kuch nahi ❌
    "gays"   -> kuch nahi ❌
"""

import logging

from pyrogram import Client, filters

import config
from database import DB
from utils import has_right, is_admin, now_str, send_log

logger = logging.getLogger(__name__)

MAX_LIST = 60


async def _allowed(client: Client, message, chat_id: int) -> bool:
    user_id = message.from_user.id
    if user_id == getattr(config, "OWNER_ID", 0):
        return True
    if message.chat.type == "private":
        owner = getattr(config, "OWNER_ID", 0)
        if owner and user_id == owner:
            return True
        main_chat = getattr(config, "MAIN_CHAT_ID", 0)
        if not main_chat:
            return False         # OWNER_ID set karo, tab DM se /lock chalega
        return await is_admin(client, main_chat, user_id)
    return await has_right(client, chat_id, user_id, "can_delete_messages") \
        or await is_admin(client, chat_id, user_id)


def _target_chat(message) -> int:
    if message.chat.type != "private":
        return message.chat.id
    return getattr(config, "MAIN_CHAT_ID", 0)


@Client.on_message(filters.command(["lock", "lockword"]), group=0)
async def lock_word(client: Client, message):
    chat_id = _target_chat(message)
    if not await _allowed(client, message, chat_id):
        await message.reply_text(
            "🛡 Sirf admins locked word set kar sakte hain."
            if message.chat.type != "private"
            else "❗ config.py me <b>OWNER_ID</b> bharo, phir DM se /lock chalega."
        )
        return

    words = [w.strip().lower() for w in message.command[1:] if w.strip()]
    if not words:
        await message.reply_text(
            "❗ Usage:\n<code>/lock gay</code>\n<code>/lock word1 word2</code>"
        )
        return

    added, already = [], []
    for word in words:
        ok = await DB.add_locked_word(word, message.from_user.id)
        (added if ok else already).append(word)

    parts = []
    if added:
        parts.append("🔒 <b>Locked:</b> " + ", ".join(f"<code>{w}</code>" for w in added))
    if already:
        parts.append("ℹ️ Pehle se locked: " + ", ".join(f"<code>{w}</code>" for w in already))
    parts.append("\nAb yeh word likhne pe warn milega (capital/small dono).")

    await message.reply_text("\n".join(parts))
    if added:
        await send_log(
            client,
            "🔒 <b>WORD LOCKED</b>\n\n"
            f"🔤 <b>Words:</b> {', '.join(added)}\n"
            f"🛡 <b>By:</b> <code>{message.from_user.id}</code>\n"
            f"🕒 <b>Time:</b> {now_str()}",
        )


@Client.on_message(filters.command(["unlock", "unlockword"]), group=0)
async def unlock_word(client: Client, message):
    chat_id = _target_chat(message)
    if not await _allowed(client, message, chat_id):
        await message.reply_text(
            "🛡 Sirf admins unlock kar sakte hain."
            if message.chat.type != "private"
            else "❗ config.py me <b>OWNER_ID</b> bharo, phir DM se /unlock chalega."
        )
        return

    words = [w.strip().lower() for w in message.command[1:] if w.strip()]
    if not words:
        await message.reply_text("❗ Usage: <code>/unlock gay</code>")
        return

    done, missing = [], []
    for word in words:
        (done if await DB.remove_locked_word(word) else missing).append(word)

    parts = []
    if done:
        parts.append("🔓 <b>Unlocked:</b> " + ", ".join(f"<code>{w}</code>" for w in done))
    if missing:
        parts.append("❌ Nahi mila: " + ", ".join(f"<code>{w}</code>" for w in missing))
    await message.reply_text("\n".join(parts))

    if done:
        await send_log(
            client,
            "🔓 <b>WORD UNLOCKED</b>\n\n"
            f"🔤 <b>Words:</b> {', '.join(done)}\n"
            f"🛡 <b>By:</b> <code>{message.from_user.id}</code>\n"
            f"🕒 <b>Time:</b> {now_str()}",
        )


@Client.on_message(filters.private & filters.command(["list"]), group=0)
async def dm_list(client: Client, message):
    if not await _allowed(client, message, _target_chat(message)):
        await message.reply_text(
            "⛔ Aap allowed nahi ho. Railway me OWNER_ID apni Telegram ID pe set karo "
            f"(aapki ID: <code>{message.from_user.id}</code>)."
        )
        return
    await locked_list(client, message)


@Client.on_message(filters.command(["locked", "lockedwords"]), group=0)
async def locked_list(client: Client, message):
    words = await DB.list_locked_words()
    if not words:
        await message.reply_text("📭 Koi locked word nahi hai.")
        return
    # saare words dikhao; Telegram limit (4096) se bachne ke liye chunks me
    chunks, cur = [], ""
    for w in words:
        item = f"<code>{w}</code>, "
        if len(cur) + len(item) > 3500:
            chunks.append(cur)
            cur = ""
        cur += item
    chunks.append(cur)
    for n, c in enumerate(chunks):
        head = f"<b>🔒 Locked words ({len(words)})</b>\n\n" if n == 0 else ""
        await message.reply_text(head + c.rstrip(", "))
