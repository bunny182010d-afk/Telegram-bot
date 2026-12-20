"""
plugins/info.py
/info        -> reply karo ya khud ke liye
               warns, join date, status, user id
/id          -> chat / user ids (debug ke liye)
"""

import html

from pyrogram import Client, enums, filters

from database import DB
from utils import full_name, get_member, human_delta, now_short, resolve_target

STATUS_TEXT = {
    enums.ChatMemberStatus.OWNER: "👑 Owner",
    enums.ChatMemberStatus.ADMINISTRATOR: "🛡 Admin",
    enums.ChatMemberStatus.MEMBER: "👤 Member",
    enums.ChatMemberStatus.RESTRICTED: "🔇 Restricted",
    enums.ChatMemberStatus.LEFT: "🚪 Left",
    enums.ChatMemberStatus.BANNED: "🚫 Banned",
}


@Client.on_message(filters.command(["info", "whois"]), group=0)
async def info_cmd(client: Client, message):
    chat = message.chat

    if chat.type == "private":
        target = message.reply_to_message.from_user if message.reply_to_message else message.from_user
        chat_id = message.chat.id
        group_name = "DM"
    else:
        target, _ = await resolve_target(client, message)
        chat_id = chat.id
        group_name = chat.title or "Group"

    if target is None:
        target = message.from_user

    warns = await DB.count_warns(chat_id, target.id)
    limit = int(await DB.get_setting(chat_id, "warn_limit", 3))

    joined_ts = await DB.get_join_date(chat_id, target.id)
    member = await get_member(client, chat_id, target.id, ttl=5)
    status = "Unknown"
    if member:
        status = STATUS_TEXT.get(member.status, str(member.status))
        if not joined_ts:
            joined = getattr(member, "joined_date", None)
            if joined:
                try:
                    joined_ts = joined.timestamp()
                except Exception:
                    joined_ts = None

    join_line = f"{human_delta(joined_ts)}" if joined_ts else "Unknown"
    if joined_ts:
        try:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            import config
            ist = ZoneInfo(getattr(config, "TIMEZONE", "Asia/Kolkata"))
            join_line += " (" + datetime.fromtimestamp(float(joined_ts), tz=ist).strftime("%d %b %Y, %I:%M %p") + ")"

        except Exception:
            pass

    username = f"@{target.username}" if getattr(target, "username", None) else "No username"

    text = (
        "👤 <b>User Info</b>\n\n"
        f"<b>Name:</b> {html.escape(full_name(target))}\n"
        f"<b>Username:</b> {username}\n"
        f"<b>ID:</b> <code>{target.id}</code>\n\n"
        f"<b>Group:</b> {html.escape(group_name)}\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Joined:</b> {join_line}\n\n"
        f"⚠️ <b>Warns:</b> {warns}/{limit}"
    )
    await message.reply_text(text, disable_web_page_preview=True)


@Client.on_message(filters.command(["id", "chatid"]), group=0)
async def id_cmd(client: Client, message):
    lines = [f"<b>Chat:</b> <code>{message.chat.id}</code>"]
    if message.from_user:
        lines.append(f"<b>You:</b> <code>{message.from_user.id}</code>")
    if message.reply_to_message and message.reply_to_message.from_user:
        lines.append(f"<b>Replied user:</b> <code>{message.reply_to_message.from_user.id}</code>")
    if message.reply_to_message:
        lines.append(f"<b>Replied msg:</b> <code>{message.reply_to_message.id}</code>")
    lines.append(f"🕒 {now_short()}")
    await message.reply_text("\n".join(lines))
