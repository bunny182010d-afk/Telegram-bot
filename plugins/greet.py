"""
plugins/greet.py
Welcome + Goodbye + join/leave log.

Texts config.py se aate hain (WELCOME_TEXT / GOODBYE_TEXT me {mention} placeholder).
Group join date DB me save hota hai -> /info me dikhta hai.
"""

import logging
import time

from pyrogram import Client, enums, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from database import DB
from utils import mention, now_str, send_log

logger = logging.getLogger(__name__)

_recent: dict = {}
DEDUPE_SECONDS = 15


def _dup(user_id: int, kind: str = "join") -> bool:
    """Join aur leave alag dedupe hote hain (join ke turant baad leave skip na ho)."""
    key = (kind, user_id)
    now = time.time()
    last = _recent.get(key)
    if last and now - last < DEDUPE_SECONDS:
        return True
    _recent[key] = now
    return False


async def _send_goodbye(client, chat_id: int, user):
    """Goodbye group me bhi aur user ke DM me bhi (agar usne bot start kiya ho)."""
    text = _goodbye_text(user)
    try:
        await client.send_message(chat_id, text, disable_web_page_preview=True)
    except Exception:
        logger.exception("goodbye (group) failed for %s", user.id)
    try:
        await client.send_message(user.id, text, disable_web_page_preview=True)
    except Exception:
        logger.info("goodbye DM failed for %s (user ne bot start nahi kiya hoga)", user.id)


def _welcome_text(user) -> str:
    try:
        return config.WELCOME_TEXT.format(mention=mention(user))
    except Exception:
        return f"😊 <b>Welcome {mention(user)}</b>"


def _goodbye_text(user) -> str:
    try:
        return config.GOODBYE_TEXT.format(mention=mention(user))
    except Exception:
        return f"👋 <b>Goodbye {mention(user)}</b>"


async def _buttons(client) -> InlineKeyboardMarkup:
    bname = (getattr(config, "BOT_USERNAME", "") or "").lstrip("@")
    try:
        me = await client.get_me()
        bname = me.username or bname
    except Exception:
        pass
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📜 Rules", url=f"https://t.me/{bname}?start=rules")],
            [InlineKeyboardButton("📢 Channel", url=getattr(config, "CHANNEL_URL", "https://t.me/epic_india"))],
        ]
    )


# ==========================================================
# WELCOME
# ==========================================================
@Client.on_message(filters.group & filters.new_chat_members, group=3)
async def welcome(client: Client, message):
    if not message.new_chat_members:
        return

    chat_id = message.chat.id
    buttons = await _buttons(client)

    for user in message.new_chat_members:
        if user.is_bot:
            continue
        if _dup(user.id):
            continue

        await DB.save_user(user.id, user.first_name, user.username)
        await DB.save_chat(chat_id, message.chat.title, getattr(message.chat, "username", None))
        await DB.add_member(chat_id, user.id)

        try:
            await client.send_message(
                chat_id,
                _welcome_text(user),
                reply_markup=buttons,
                disable_web_page_preview=True,
            )
        except Exception:
            logger.exception("welcome failed for %s", user.id)

        await send_log(
            client,
            "✅ <b>NEW JOIN</b>\n\n"
            f"👤 <b>Name:</b> {user.first_name} {user.last_name or ''}\n"
            f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
            f"🔗 <b>Username:</b> @{user.username if user.username else 'No Username'}\n"
            f"👥 <b>Group:</b> {message.chat.title}\n"
            f"🕒 <b>Joined At:</b> {now_str()}",
        )


# ==========================================================
# GOODBYE
# ==========================================================
@Client.on_message(filters.group & filters.left_chat_member, group=3)
async def goodbye(client: Client, message):
    user = message.left_chat_member
    if not user or user.is_bot:
        return
    if _dup(user.id, "leave"):
        return

    await _send_goodbye(client, message.chat.id, user)

    await send_log(
        client,
        "❌ <b>LEFT</b>\n\n"
        f"👤 <b>Name:</b> {user.first_name}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"👥 <b>Group:</b> {message.chat.title}\n"
        f"🕒 <b>Left At:</b> {now_str()}",
    )


# ==========================================================
# BACKUP: join/leave via invite link ya admin add
# ==========================================================
@Client.on_chat_member_updated(group=4)
async def member_update(client: Client, update):
    try:
        chat = update.chat
        if not chat or chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
            return

        new = update.new_chat_member
        old = update.old_chat_member

        # joined
        if new and new.user and not new.user.is_bot:
            was_in = old and old.status in (
                enums.ChatMemberStatus.MEMBER,
                enums.ChatMemberStatus.ADMINISTRATOR,
                enums.ChatMemberStatus.OWNER,
                enums.ChatMemberStatus.RESTRICTED,
            )
            if not was_in and new.status in (
                enums.ChatMemberStatus.MEMBER,
                enums.ChatMemberStatus.RESTRICTED,
            ):
                if _dup(new.user.id):
                    return
                await DB.save_user(new.user.id, new.user.first_name, new.user.username)
                await DB.add_member(chat.id, new.user.id)
                buttons = await _buttons(client)
                await client.send_message(
                    chat.id, _welcome_text(new.user), reply_markup=buttons,
                    disable_web_page_preview=True,
                )
                await send_log(
                    client,
                    "✅ <b>NEW JOIN (via link/add)</b>\n"
                    f"👤 {new.user.first_name} (<code>{new.user.id}</code>)\n"
                    f"👥 {chat.title}\n🕒 {now_str()}",
                )

        # left
        elif old and new and new.user and not new.user.is_bot:
            if new.status in (enums.ChatMemberStatus.LEFT, enums.ChatMemberStatus.BANNED) \
                    and old.status in (
                        enums.ChatMemberStatus.MEMBER,
                        enums.ChatMemberStatus.RESTRICTED,
                        enums.ChatMemberStatus.ADMINISTRATOR,
                    ):
                if _dup(new.user.id, "leave"):
                    return
                await _send_goodbye(client, chat.id, new.user)
                await send_log(
                    client,
                    "❌ <b>LEFT</b>\n"
                    f"👤 {new.user.first_name} (<code>{new.user.id}</code>)\n"
                    f"👥 {chat.title}\n🕒 {now_str()}",
                )
    except Exception:
        logger.exception("member_update failed")
