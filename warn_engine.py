"""
utils/warn_engine.py
Warn dena, 3/3 pe ban karna, aur DM notification bhejna.

Rules jo is file me implement hue hain:
  * Warn message group me user ko MENTION nahi karta (sirf reply).
  * Uske saath "Reason" button hota hai -> deep link se bot DM khulta hai.
  * DM me reason sirf usi user ko (asi user) aur group ke admins ko dikhta hai.
  * warn_limit (default 3) poore hone par user auto ban.
"""

import html
import logging
import time

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from database import DB
from utils.helpers import full_name, invalidate_member, now_str, send_log

logger = logging.getLogger(__name__)

_dm_cooldown: dict = {}


def _esc(text) -> str:
    return html.escape(str(text or ""))


async def notify_dm(client, user_id: int, text: str, cooldown_key: str = None) -> bool:
    """User ko DM (sirf jab usne bot start kiya ho). Spam na ho isliye cooldown."""
    if not user_id:
        return False
    try:
        if not await DB.dm_open(user_id):
            return False
    except Exception:
        return False

    if cooldown_key:
        last = _dm_cooldown.get(cooldown_key)
        window = int(getattr(config, "DM_NOTIFY_COOLDOWN", 3600))
        if last and time.time() - last < window:
            return False
        _dm_cooldown[cooldown_key] = time.time()

    try:
        await client.send_message(user_id, text, disable_web_page_preview=True)
        return True
    except Exception:
        logger.info("DM notify failed for %s", user_id)
        return False


async def _ban_user(client, chat_id: int, user_id: int) -> bool:
    try:
        await client.ban_chat_member(chat_id, user_id)
        return True
    except Exception:
        logger.exception("ban_chat_member failed for %s in %s", user_id, chat_id)
        return False


async def ban_for_warns(client, chat_id: int, user, count: int, limit: int,
                        chat_title: str = None) -> bool:
    name = _esc(full_name(user))
    ok = await _ban_user(client, chat_id, user.id)
    invalidate_member(chat_id, user.id)
    if not ok:
        return False

    title = _esc(chat_title or "the group")
    await client.send_message(
        chat_id,
        f"🚫 <b>{name}</b> has been banned.\n\n"
        f"<b>Reason:</b> {limit}/{limit} warnings reached.",
        disable_web_page_preview=True,
    )

    support = getattr(config, "SUPPORT_USERNAME", "@E_admi_n")
    await notify_dm(
        client,
        user.id,
        f"🚫 You are banned by an admin in {getattr(config, 'MAIN_GROUP_USERNAME', '@epic_india')}\n"
        f"Contact {support} for more info.",
        cooldown_key=f"ban:{chat_id}:{user.id}",
    )

    await send_log(
        client,
        "🚫 <b>BANNED (WARN LIMIT)</b>\n\n"
        f"👤 <b>User:</b> {name}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"👥 <b>Group:</b> {title}\n"
        f"⚠️ <b>Warns:</b> {count}/{limit}\n"
        f"🕒 <b>Time:</b> {now_str()}",
    )
    return True


async def warn_user(client, chat_id: int, user, reason: str,
                    reply_to_message_id: int = None, admin_id: int = None,
                    chat_title: str = None, silent_in_group: bool = False):
    """Warn deta hai. Returns (count, limit)."""
    name = full_name(user)
    warn_id, count = await DB.add_warn(
        chat_id=chat_id,
        user_id=user.id,
        user_name=name,
        chat_title=chat_title or "",
        reason=reason,
        admin_id=admin_id or 0,
    )

    limit = int(await DB.get_setting(chat_id, "warn_limit", getattr(config, "WARN_LIMIT", 3)))

    if not silent_in_group:
        from utils.helpers import bot_username
        bname = await bot_username(client)
        link = f"https://t.me/{bname}?start=warn_{warn_id}"
        text = (
            "⚠️ <b>You are warned.</b>\n\n"
            f"<b>Warns:</b> {count}/{limit}\n"
            "Press the button below to know the reason."
        )
        keyboard = InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔍 Reason", url=link)]]
        )
        try:
            await client.send_message(
                chat_id,
                text,
                reply_markup=keyboard,
                reply_to_message_id=reply_to_message_id,
                disable_web_page_preview=True,
            )
        except Exception:
            try:
                await client.send_message(chat_id, text, reply_markup=keyboard)
            except Exception:
                logger.exception("Warn message send failed")

    await send_log(
        client,
        "⚠️ <b>WARN</b>\n\n"
        f"👤 <b>User:</b> {_esc(name)}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"👥 <b>Group:</b> {_esc(chat_title or 'Unknown')}\n"
        f"📝 <b>Reason:</b> {_esc(reason)}\n"
        f"📊 <b>Warns:</b> {count}/{limit}\n"
        f"🛡 <b>Moderator:</b> <code>{admin_id or 'auto'}</code>\n"
        f"🕒 <b>Time:</b> {now_str()}",
    )

    if count >= limit:
        await ban_for_warns(client, chat_id, user, count, limit, chat_title)

    return count, limit
