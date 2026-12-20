"""
plugins/protection.py
Group protection ka poora dimaag:

  1. Banned user      -> message delete + DM ("banned by an admin ... contact @E_admi_n")
  2. Muted user       -> message delete + DM ("admin won't let you to chat more ...")
  3. Night lock       -> 12AM-5AM media/gif/sticker/document delete + notify (NO warn)
  4. Locked word      -> warn ("sent a banned word -word-")   [exact word, case-insensitive]
  5. Anti-link / URL  -> warn ("sent URL")
  6. Long message     -> warn ("flood")   (>3000 chars)
  7. Flood            -> warn ("flood")   (5 msgs / 20 sec)

Admins aur bots pe kuch nahi lagta.
"""

import asyncio
import logging

from pyrogram import Client, enums, filters

import config
from database import DB
from utils import (
    auto_delete,
    flood_hit,
    get_member,
    has_link,
    is_admin,
    is_night_now,
    media_kind,
    mention,
    notify_dm,
    now_str,
    send_log,
    warn_user,
    word_in_text,
)

logger = logging.getLogger(__name__)

_known_chats: set = set()

NIGHT_NOTICE = (
    "🌙 <b>Night Lock</b>\n\n"
    "{mention} 12:00 AM se 5:00 AM tak media, GIF, sticker aur document "
    "allowed nahi hai. Message delete kar diya gaya hai."
)


async def _delete(message, why: str) -> bool:
    try:
        await message.delete()
        return True
    except Exception as exc:
        logger.warning(
            "delete failed in %s (%s): %s - bot ko 'Delete messages' admin right do",
            message.chat.id, why, exc,
        )
        return False


def _msg_has_link(message) -> bool:
    text = message.text or message.caption or ""
    if has_link(text):
        return True
    entities = (message.entities or []) + (message.caption_entities or [])
    for ent in entities:
        name = getattr(ent.type, "name", str(ent.type)).upper()
        if name in ("URL", "TEXT_LINK"):
            return True
    return bool(getattr(message, "web_page", None))


@Client.on_message(filters.group & ~filters.service, group=1)
async def guard(client: Client, message):
    user = message.from_user
    if not user or user.is_self:
        return
    # anonymous admin / channel post
    if getattr(message, "sender_chat", None):
        return

    chat_id = message.chat.id
    chat_title = message.chat.title or ""

    if chat_id not in _known_chats:
        try:
            await DB.save_chat(chat_id, chat_title, getattr(message.chat, "username", None))
            _known_chats.add(chat_id)
        except Exception:
            pass

    # admins ko chhod do
    if await is_admin(client, chat_id, user.id):
        return

    settings = await DB.get_settings(chat_id)

    # ------------------------------------------------ banned / muted
    member = await get_member(client, chat_id, user.id, ttl=45)
    status = getattr(member, "status", None) if member else None
    if status == enums.ChatMemberStatus.BANNED:
        try:
            await message.delete()
            await send_log(
                client,
                "🗑 <b>MESSAGE DELETED</b>\n\n"
                f"👤 <b>User:</b> {mention(user)} (<code>{user.id}</code>)\n"
                f"👥 <b>Group:</b> {chat_title}\n"
                f"📝 <b>Reason:</b> {'muted user' if getattr(member, 'is_member', False) else 'banned user'}\n"
                f"🕒 <b>Time:</b> {now_str()}",
            )
        except Exception:
            pass
        support = getattr(config, "SUPPORT_USERNAME", "@E_admi_n")
        group = getattr(config, "MAIN_GROUP_USERNAME", "@epic_india")
        if getattr(member, "is_member", False):
            await notify_dm(
                client,
                user.id,
                f"🔇 You are muted.\n\nAn admin won't let you chat in {group}.\n"
                f"Contact {support} for more info.",
                cooldown_key=f"mute:{chat_id}:{user.id}",
            )
        else:
            await notify_dm(
                client,
                user.id,
                f"🚫 You are banned by an admin in {group}\n"
                f"Contact {support} for more info.",
                cooldown_key=f"ban:{chat_id}:{user.id}",
            )
        return

    # ------------------------------------------------ night lock (media + links, NO warn)
    if settings.get("nightlock") and is_night_now():
        kind = media_kind(message) or ("link" if _msg_has_link(message) else "")
        if kind:
            if await _delete(message, "night lock"):
                await send_log(
                    client,
                    "🌙 <b>MESSAGE DELETED (NIGHT LOCK)</b>\n\n"
                    f"👤 <b>User:</b> {mention(user)} (<code>{user.id}</code>)\n"
                    f"👥 <b>Group:</b> {chat_title}\n"
                    f"📦 <b>Type:</b> {kind}\n"
                    f"🕒 <b>Time:</b> {now_str()}",
                )
            try:
                notice = await client.send_message(
                    chat_id,
                    NIGHT_NOTICE.format(mention=mention(user)),
                    disable_web_page_preview=True,
                )
                asyncio.create_task(
                    auto_delete(notice, int(getattr(config, "NIGHT_NOTICE_DELETE_AFTER", 10)))
                )
            except Exception:
                logger.info("night lock notice failed in %s", chat_id)
            return

    text = message.text or message.caption or ""

    # commands pe kuch nahi
    if text.startswith("/"):
        return

    # ------------------------------------------------ locked words
    try:
        locked = await DB.list_locked_words()
    except Exception:
        locked = []
    for word in locked:
        if word_in_text(text, word):
            await _delete(message, "locked word")
            await warn_user(
                client,
                chat_id,
                user,
                f"sent a banned word -{word}-",
                reply_to_message_id=None,
                chat_title=chat_title,
            )
            return

    # ------------------------------------------------ anti link / URL
    if settings.get("antilink") and _msg_has_link(message):
        await _delete(message, "link")
        await warn_user(
            client,
            chat_id,
            user,
            "sent URL",
            reply_to_message_id=None,
            chat_title=chat_title,
        )
        return

    # ------------------------------------------------ too long
    max_len = int(getattr(config, "MAX_MESSAGE_LENGTH", 3000))
    if len(text) > max_len:
        await warn_user(
            client,
            chat_id,
            user,
            "flood",
            reply_to_message_id=None,
            chat_title=chat_title,
        )
        return

    # ------------------------------------------------ flood
    if settings.get("antiflood"):
        limit = int(settings.get("flood_limit", getattr(config, "FLOOD_LIMIT", 5)))
        window = int(settings.get("flood_window", getattr(config, "FLOOD_WINDOW", 20)))
        if flood_hit(chat_id, user.id, limit, window):
            await warn_user(
                client,
                chat_id,
                user,
                "flood",
                reply_to_message_id=None,
                chat_title=chat_title,
            )
            return
