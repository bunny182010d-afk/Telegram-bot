"""
plugins/greet.py - Sirf Goodbye
Rules from config.py
"""

import logging
import time

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import config
import utils

logger = logging.getLogger(__name__)

goodbyed = {}

def already_sent(uid):
    now = time.time()
    if uid in goodbyed and now - goodbyed[uid] < 10:
        return True
    goodbyed[uid] = now
    return False

# ==========================================
# GOODBYE ONLY
# ==========================================

@Client.on_message(filters.group & filters.left_chat_member)
async def goodbye(client: Client, message):
    if not message.left_chat_member:
        return

    user = message.left_chat_member
    if user.is_bot:
        return
    if already_sent(user.id):
        return

    try:
        mention = utils.mention(user)

        # Goodbye Text - config.py se
        try:
            text = config.GOODBYE_TEXT.format(mention=mention)
        except Exception:
            text = f"👋 <b>Bye Bye {mention}</b> 👋\n\nEPIC INDIA se chale gaye, phir milenge!"

        btn = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 EPIC INDIA Channel", url="https://t.me/epic_india")]
        ])

        await message.reply_text(text, reply_markup=btn)

    except Exception:
        logger.exception("Goodbye failed %s", user.id)


# ==========================================
# WELCOME
# ==========================================
welcomed = {}


@Client.on_message(filters.group & filters.new_chat_members, group=3)
async def welcome(client: Client, message):
    bname = (getattr(config, "BOT_USERNAME", "") or "").lstrip("@")
    try:
        bname = (await client.get_me()).username or bname
    except Exception:
        pass
    btn = InlineKeyboardMarkup([
        [InlineKeyboardButton("📜 Rules", url=f"https://t.me/{bname}?start=rules")],
        [InlineKeyboardButton("📢 EPIC INDIA Channel", url=getattr(config, "CHANNEL_URL", "https://t.me/epic_india"))],
    ])
    for user in message.new_chat_members or []:
        if user.is_bot:
            continue
        now = time.time()
        if now - welcomed.get(user.id, 0) < 10:
            continue
        welcomed[user.id] = now
        try:
            try:
                text = config.WELCOME_TEXT.format(mention=utils.mention(user))
            except Exception:
                text = f"😊 <b>Welcome {utils.mention(user)}</b>"
            await message.reply_text(text, reply_markup=btn, disable_web_page_preview=True)
        except Exception:
            logger.exception("Welcome failed %s", user.id)
