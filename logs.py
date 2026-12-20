"""
plugins/logs.py
Message edit + delete ka log channel record.

(Tip: Bot API bots ko dusron ki delete updates nahi milti, isliye bot
khud jo delete karta hai wo protection.py / admin commands se log hota hai.
Yahan edited messages ka before/after track hota hai.)
"""

import logging
from collections import OrderedDict

from pyrogram import Client, filters

from utils import mention, now_str, send_log

logger = logging.getLogger(__name__)

_cache: "OrderedDict" = OrderedDict()
MAX_PER_CHAT = 400
MAX_CHATS = 60


def _remember(chat_id: int, msg_id: int, text: str):
    bucket = _cache.setdefault(chat_id, OrderedDict())
    bucket[msg_id] = text
    if len(bucket) > MAX_PER_CHAT:
        bucket.popitem(last=False)
    if len(_cache) > MAX_CHATS:
        try:
            _cache.popitem(last=False)
        except Exception:
            pass


def _recall(chat_id: int, msg_id: int):
    bucket = _cache.get(chat_id)
    if not bucket:
        return None
    return bucket.get(msg_id)


@Client.on_message(filters.group & (filters.text | filters.caption), group=5)
async def cache_messages(client: Client, message):
    if not message.from_user:
        return
    _remember(message.chat.id, message.id, message.text or message.caption or "")


@Client.on_edited_message(filters.group, group=5)
async def on_edit(client: Client, message):
    user = message.from_user
    if not user or user.is_self:
        return
    old = _recall(message.chat.id, message.id)
    new = message.text or message.caption or ""
    _remember(message.chat.id, message.id, new)

    link = ""
    try:
        if getattr(message.chat, "username", None):
            link = f"\n🔗 https://t.me/{message.chat.username}/{message.id}"
        elif str(message.chat.id).startswith("-100"):
            link = f"\n🔗 https://t.me/c/{str(message.chat.id)[4:]}/{message.id}"
    except Exception:
        link = ""

    await send_log(
        client,
        "✏️ <b>MESSAGE EDITED</b>\n\n"
        f"👤 <b>User:</b> {mention(user)} (<code>{user.id}</code>)\n"
        f"👥 <b>Group:</b> {message.chat.title}\n\n"
        f"<b>Before:</b>\n{(old or '— (bot ne pehle nahi dekha)')[:800]}\n\n"
        f"<b>After:</b>\n{(new or '—')[:800]}\n\n"
        f"🕒 <b>Time:</b> {now_str()}{link}",
    )
