"""
plugins/member_logs.py
Log channel me sirf yeh: join, left, ban, unban, promotion, demotion
(ban/unban/promote/demote me "kisne -> kispe" dikhta hai).

Bot ko group me admin hona chahiye, warna Telegram member updates nahi bhejta.
"""

import logging

import time

from pyrogram import Client, enums, filters

from utils import mention, now_str, send_log

logger = logging.getLogger(__name__)

S = enums.ChatMemberStatus
ADMINS = (S.ADMINISTRATOR, S.OWNER)
IN_CHAT = (S.MEMBER, S.RESTRICTED, S.ADMINISTRATOR, S.OWNER)


_seen: dict = {}


def _dup(chat_id, user_id, title) -> bool:
    now = time.time()
    for k in [k for k, t in _seen.items() if now - t > 30]:
        _seen.pop(k, None)
    key = (chat_id, user_id, title)
    if key in _seen:
        return True
    _seen[key] = now
    return False


@Client.on_message(filters.group & filters.service, group=4)
async def service_logs(client: Client, message):
    """Fallback: join/left service messages (agar member update na aaye)."""
    try:
        chat = message.chat
        rows = []
        for u in (message.new_chat_members or []):
            rows.append(("➕", "JOIN", u))
        if message.left_chat_member:
            rows.append(("🚪", "LEFT", message.left_chat_member))
        for icon, title, u in rows:
            if u.is_bot and u.is_self:
                continue
            if _dup(chat.id, u.id, title):
                continue
            lines = [f"{icon} <b>{title}</b>\n", f"👤 <b>User:</b> {_who(u)}"]
            if u.username:
                lines.append(f"🔗 <b>Username:</b> @{u.username}")
            lines.append(f"👥 <b>Group:</b> {chat.title}")
            lines.append(f"🕒 <b>Time:</b> {now_str()}")
            await send_log(client, "\n".join(lines))
    except Exception:
        logger.exception("service_logs failed")


def _who(u) -> str:
    return f"{mention(u)} (<code>{u.id}</code>)"


@Client.on_chat_member_updated(group=4)
async def member_logs(client: Client, update):
    try:
        chat = update.chat
        if not chat or chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
            return
        new, old = update.new_chat_member, update.old_chat_member
        if not new or not new.user:
            return
        user, actor = new.user, update.from_user
        ns = new.status
        os_ = old.status if old else None

        title = icon = None
        by = ""

        if ns == S.BANNED and os_ != S.BANNED:
            icon, title = "🚫", "BAN"
        elif os_ == S.BANNED and ns != S.BANNED:
            icon, title = "✅", "UNBAN"
        elif ns in ADMINS and os_ not in ADMINS:
            icon, title = "⬆️", "PROMOTION"
        elif os_ in ADMINS and ns not in ADMINS:
            icon, title = "⬇️", "DEMOTION"
        elif ns in IN_CHAT and os_ not in IN_CHAT:
            icon, title = "➕", "JOIN"
        elif ns == S.LEFT and os_ in IN_CHAT:
            icon, title = "🚪", "LEFT"
        if not title:
            return
        if _dup(chat.id, user.id, title):
            return
        # bot ke apne commands (/ban, /promote ...) admin_mod already log karta hai
        if actor and actor.is_self and title in ("BAN", "UNBAN", "PROMOTION", "DEMOTION"):
            return

        # admin hat kar group se bhi gaya (ban/leave): sirf ban/left log hoga
        if title == "DEMOTION" and ns in (S.BANNED, S.LEFT):
            title = None
            if ns == S.BANNED:
                icon, title = "🚫", "BAN"
            else:
                icon, title = "🚪", "LEFT"

        lines = [f"{icon} <b>{title}</b>\n"]
        if title in ("BAN", "UNBAN", "PROMOTION", "DEMOTION"):
            lines.append(f"👮 <b>By:</b> {_who(actor) if actor else 'Unknown'}")
            lines.append(f"👤 <b>To:</b> {_who(user)}")
        elif title == "LEFT" and actor and actor.id != user.id:
            lines.append(f"👤 <b>User:</b> {_who(user)}")
            lines.append(f"👮 <b>Removed by:</b> {_who(actor)}")
        elif title == "JOIN" and actor and actor.id != user.id:
            lines.append(f"👤 <b>User:</b> {_who(user)}")
            lines.append(f"👮 <b>Added by:</b> {_who(actor)}")
        else:
            lines.append(f"👤 <b>User:</b> {_who(user)}")
        if user.username:
            lines.append(f"🔗 <b>Username:</b> @{user.username}")
        lines.append(f"👥 <b>Group:</b> {chat.title}")
        lines.append(f"🕒 <b>Time:</b> {now_str()}")

        await send_log(client, "\n".join(lines))
    except Exception:
        logger.exception("member_logs failed")
