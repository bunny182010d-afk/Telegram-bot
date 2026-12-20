"""
plugins/start.py
DM side:

  /start              -> welcome + buttons
  /start rules        -> RULES_TEXT (welcome message ke Rules button se aata hai)
  /start warn_<id>    -> warn ka reason (sirf warned user + group admins ko)
  /help               -> commands list

Har private message pe user ko DB me save karta hai (dm_open = 1),
isliye ban/mute hone par bot usko DM kar sakta hai.
"""

import html
import logging

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from database import DB
from utils import is_admin, mention, now_str

logger = logging.getLogger(__name__)


async def _menu(client):
    from utils import bot_username
    bname = await bot_username(client)
    channel = getattr(config, "CHANNEL_URL", "https://t.me/epic_india")
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📜 Rules", url=f"https://t.me/{bname}?start=rules")],
            [InlineKeyboardButton("📢 Channel", url=channel)],
        ]
    )


async def _warn_view(client: Client, message, payload: str):
    try:
        warn_id = int(payload.split("_", 1)[1])
    except (IndexError, ValueError):
        await message.reply_text("❓ Invalid warning link.")
        return

    warn = await DB.get_warn(warn_id)
    if not warn:
        await message.reply_text("⌛ This warning is no longer available.")
        return

    clicker = message.from_user
    chat_id = warn["chat_id"]
    limit = int(await DB.get_setting(chat_id, "warn_limit", getattr(config, "WARN_LIMIT", 3)))
    count = await DB.count_warns(chat_id, warn["user_id"])
    user_name = warn["user_name"] or "this user"

    # ---------- 1. warned user ----------
    if clicker.id == warn["user_id"]:
        await message.reply_text(
            "⚠️ <b>You are warned!</b>\n\n"
            f"<b>You are warned because:</b> {html.escape(warn['reason'] or 'group rules violation')}\n\n"
            f"<b>Your warn count:</b> {count}/{limit}\n\n"
            f"After {limit}/{limit} warns you will be banned from the group.\n"
            f"If you think this is wrong, contact {getattr(config, 'SUPPORT_USERNAME', '@E_admi_n')}.",
            disable_web_page_preview=True,
        )
        return

    # ---------- 2. admins of that group ----------
    if await is_admin(client, chat_id, clicker.id):
        warned_by = warn["admin_id"] or 0
        await message.reply_text(
            "🛡 <b>Warn details (admin view)</b>\n\n"
            f"👤 <b>User:</b> {html.escape(user_name)}\n"
            f"🆔 <b>ID:</b> <code>{warn['user_id']}</code>\n"
            f"👥 <b>Group:</b> {html.escape(warn['chat_title'] or str(chat_id))}\n"
            f"📝 <b>Reason:</b> {html.escape(warn['reason'] or '—')}\n"
            f"📊 <b>Warns:</b> {count}/{limit}\n"
            f"🛡 <b>Given by:</b> <code>{warned_by or 'auto (protection)'}</code>\n"
            f"🕒 <b>Time:</b> {now_str()}",
            disable_web_page_preview=True,
        )
        return

    # ---------- 3. koi aur ----------
    await message.reply_text(
        f"🙃 Oops! This doesn't seem like you are warned — it's for {html.escape(user_name)}."
    )


@Client.on_message(filters.private & filters.command(["start", "help"]), group=0)
async def start_cmd(client: Client, message):
    await DB.save_user(
        message.from_user.id,
        message.from_user.first_name,
        message.from_user.username,
        dm_open=True,
    )

    command = message.command[0].lower()
    payload = message.command[1] if len(message.command) > 1 else ""

    if payload:
        low = payload.lower()
        if low == "rules":
            await message.reply_text(
                "📜 <b>Group Rules</b>\n\n"
                f"{getattr(config, 'RULES_TEXT', 'Rules set nahi hain.')}",
                disable_web_page_preview=True,
                reply_markup=await _menu(client),
            )
            return
        if low.startswith("warn_"):
            await _warn_view(client, message, low)
            return

    if command == "help":
        await message.reply_text(
            "<b>🤖 Commands</b>\n\n"
            "<b>Sabke liye:</b>\n"
            "/info — warns, join date, status, user id\n"
            "/rules — group rules\n"
            "/id — chat/user ids\n\n"
            "<b>Admins (group):</b>\n"
            "/pin /unpin — reply karke\n"
            "/ban /unban /kick — reply ya user id\n"
            "/mute [minutes] /unmute\n"
            "/promote — sirf basic rights (pin, delete, invite, video chat)\n"
            "/demote\n"
            "/warn /resetwarns\n"
            "/filter <word> — reply karke saved message\n"
            "/wipe <word> — filter hatao\n"
            "/filters — list\n"
            "/antilink on|off · /antiflood on|off · /nightlock on|off\n"
            "/warnlimit 3 · /flood 5 20 · /settings\n\n"
            "<b>DM me:</b>\n"
            "/lock <word> — banned word (case-insensitive, poora word)\n"
            "/unlock <word>\n"
            "/locked — list",
            disable_web_page_preview=True,
        )
        return

    await message.reply_text(
        f"👋 Hi {html.escape(message.from_user.first_name or 'there')}!\n\n"
        f"This bot is only made for {getattr(config, 'MAIN_GROUP_USERNAME', '@epic_india')}.\n\n"
        "Group me join karo aur rules padho — baaki kaam admin commands se hota hai.\n\n"
        "Neeche buttons se rules dekh sakte ho.",
        reply_markup=await _menu(client),
        disable_web_page_preview=True,
    )


@Client.on_message(filters.private & ~filters.command(["start", "help"]), group=3)
async def remember_dm(client: Client, message):
    """Koi bhi DM = user ne bot start kiya hua hai (banned/muted DM ke liye zaroori)."""
    if not message.from_user:
        return
    try:
        await DB.save_user(
            message.from_user.id,
            message.from_user.first_name,
            message.from_user.username,
            dm_open=True,
        )
    except Exception:
        logger.exception("save_user failed")


@Client.on_message(filters.group & filters.command(["rules", "rule"]), group=0)
async def rules_cmd(client: Client, message):
    bname = (getattr(config, "BOT_USERNAME", "") or "").lstrip("@")
    try:
        me = await client.get_me()
        bname = me.username or bname
    except Exception:
        pass
    await message.reply_text(
        f"📜 <b>Rules</b>\n\n{getattr(config, 'RULES_TEXT', 'Rules set nahi hain.')}",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("📜 Rules in DM", url=f"https://t.me/{bname}?start=rules")]]
        ),
        disable_web_page_preview=True,
    )
