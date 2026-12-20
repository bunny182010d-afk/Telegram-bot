"""
plugins/admin_mod.py
Group admin commands (sirf sahi rights wale admins):

  /pin      /unpin
  /ban      /unban      /kick
  /mute [minutes]        /unmute
  /promote              /demote
  /warn                 /resetwarns
  /settings
  /antilink on|off      /antiflood on|off      /nightlock on|off
  /warnlimit N          /flood N W

/promote = sirf BASIC rights:
   pin messages ✅ | delete messages ✅ | invite users ✅ | manage video chat ✅ | manage topics (edit tags) ✅
   ban members ❌ | change chat info ❌ | promote users ❌ | remain anonymous ❌
"""

import logging

from pyrogram import Client, enums, filters
from pyrogram.types import ChatPermissions, ChatPrivileges

import config
from database import DB
from utils import (
    flood_reset,
    full_name,
    has_right,
    invalidate_member,
    is_admin,
    mention,
    now_str,
    resolve_target,
    send_log,
    warn_user,
)

logger = logging.getLogger(__name__)

BASIC_PRIVILEGES = ChatPrivileges(
    can_manage_chat=False,
    can_delete_messages=True,
    can_manage_video_chats=True,
    can_restrict_members=False,
    can_promote_members=False,
    can_change_info=False,
    can_invite_users=True,
    can_pin_messages=True,
    is_anonymous=False,
)

NO_PRIVILEGES = ChatPrivileges(
    can_manage_chat=False,
    can_delete_messages=False,
    can_manage_video_chats=False,
    can_restrict_members=False,
    can_promote_members=False,
    can_change_info=False,
    can_invite_users=False,
    can_pin_messages=False,
    is_anonymous=False,
)

UNMUTE_PERMISSIONS = ChatPermissions(
    can_send_messages=True,
    can_send_media_messages=True,
    can_send_other_messages=True,
    can_send_polls=True,
    can_add_web_page_previews=True,
    can_change_info=False,
    can_invite_users=True,
    can_pin_messages=False,
)


# ==========================================================
# helpers
# ==========================================================
async def _need(client, message, right: str, label: str) -> bool:
    if await has_right(client, message.chat.id, message.from_user.id, right):
        return True
    await message.reply_text(f"🛡 Yeh command sirf un admins ke liye hai jinke paas <b>{label}</b> right ho.")
    return False


async def _target_ok(client, message, target) -> bool:
    me = await client.get_me()
    if target is None:
        await message.reply_text(
            "❗ Kisi ka message reply karke likho, ya user id / @username do.\n"
            "Jaise: <code>/ban 123456789 spam</code>"
        )
        return False
    if target.id == me.id:
        await message.reply_text("😅 Main khud ko yeh nahi kar sakta.")
        return False
    if target.id == message.from_user.id:
        await message.reply_text("😅 Khud pe yeh apply nahi kar sakte.")
        return False
    if target.id == getattr(config, "OWNER_ID", 0):
        await message.reply_text("👑 Owner pe action nahi le sakta.")
        return False
    if await is_admin(client, message.chat.id, target.id):
        if message.from_user.id != getattr(config, "OWNER_ID", 0):
            await message.reply_text("🛡 Yeh admin hai — pehle demote karo.")
            return False
    return True


async def _log(client, title, emoji, message, target, reason=""):
    await send_log(
        client,
        f"{emoji} <b>{title}</b>\n\n"
        f"👤 <b>User:</b> {mention(target)} (<code>{target.id}</code>)\n"
        f"👥 <b>Group:</b> {message.chat.title}\n"
        f"📝 <b>Reason:</b> {reason or '—'}\n"
        f"🛡 <b>By:</b> {mention(message.from_user)} (<code>{message.from_user.id}</code>)\n"
        f"🕒 <b>Time:</b> {now_str()}",
    )


# ==========================================================
# PIN / UNPIN
# ==========================================================
@Client.on_message(filters.group & filters.command(["pin", "unpin"]), group=0)
async def pin_cmd(client: Client, message):
    if not await _need(client, message, "can_pin_messages", "Pin messages"):
        return
    if not message.reply_to_message:
        await message.reply_text("❗ Kisi message ko reply karke <code>/pin</code> likho.")
        return
    try:
        if message.command[0].lower() == "pin":
            await message.reply_to_message.pin(disable_notification=False)
            action, emoji = "MESSAGE PINNED", "📌"
        else:
            await message.reply_to_message.unpin()
            action, emoji = "MESSAGE UNPINNED", "📍"
    except Exception:
        logger.exception("pin failed")
        await message.reply_text("⚠️ Pin nahi ho paya — bot ko 'Pin messages' right do.")
        return
    await _log(client, action, emoji, message, message.reply_to_message.from_user)


# ==========================================================
# BAN / UNBAN / KICK / MUTE / UNMUTE
# ==========================================================
@Client.on_message(filters.group & filters.command(["ban", "tban"]), group=0)
async def ban_cmd(client: Client, message):
    if not await _need(client, message, "can_restrict_members", "Ban users"):
        return
    target, reason = await resolve_target(client, message)
    if not await _target_ok(client, message, target):
        return
    try:
        await client.ban_chat_member(message.chat.id, target.id)
    except Exception:
        logger.exception("ban failed")
        await message.reply_text("⚠️ Ban nahi ho paya — bot ko 'Ban users' right do.")
        return
    invalidate_member(message.chat.id, target.id)
    flood_reset(message.chat.id, target.id)
    await message.reply_text(f"🚫 <b>{full_name(target)}</b> banned.")
    await _log(client, "BANNED", "🚫", message, target, reason)


@Client.on_message(filters.group & filters.command(["unban"]), group=0)
async def unban_cmd(client: Client, message):
    if not await _need(client, message, "can_restrict_members", "Ban users"):
        return
    target, reason = await resolve_target(client, message)
    if target is None:
        await message.reply_text("❗ <code>/unban 123456789</code> ya reply karke likho.")
        return
    try:
        await client.unban_chat_member(message.chat.id, target.id)
    except Exception:
        logger.exception("unban failed")
        await message.reply_text("⚠️ Unban nahi ho paya.")
        return
    invalidate_member(message.chat.id, target.id)
    warns = await DB.count_warns(message.chat.id, target.id)
    await message.reply_text(
        f"✅ <b>{full_name(target)}</b> unbanned."
        + (f"\n⚠️ Warns abhi bhi <b>{warns}</b> hain — <code>/resetwarns</code> se clear karo." if warns else "")
    )
    await _log(client, "UNBANNED", "✅", message, target, reason)


@Client.on_message(filters.group & filters.command(["kick"]), group=0)
async def kick_cmd(client: Client, message):
    if not await _need(client, message, "can_restrict_members", "Ban users"):
        return
    target, reason = await resolve_target(client, message)
    if not await _target_ok(client, message, target):
        return
    try:
        await client.ban_chat_member(message.chat.id, target.id)
        await client.unban_chat_member(message.chat.id, target.id)
    except Exception:
        logger.exception("kick failed")
        await message.reply_text("⚠️ Kick nahi ho paya.")
        return
    invalidate_member(message.chat.id, target.id)
    await message.reply_text(f"👢 <b>{full_name(target)}</b> kicked.")
    await _log(client, "KICKED", "👢", message, target, reason)


@Client.on_message(filters.group & filters.command(["mute", "tmute"]), group=0)
async def mute_cmd(client: Client, message):
    if not await _need(client, message, "can_restrict_members", "Ban users"):
        return
    target, reason = await resolve_target(client, message)
    if not await _target_ok(client, message, target):
        return

    minutes = 0
    args = message.command[1:]
    if args and args[0].isdigit():
        minutes = int(args[0])
        reason = " ".join(args[1:]).strip()

    restrict_kwargs = {}
    if minutes:
        from datetime import datetime, timedelta, timezone
        restrict_kwargs["until_date"] = datetime.now(timezone.utc) + timedelta(minutes=minutes)

    try:
        await client.restrict_chat_member(
            message.chat.id, target.id, ChatPermissions(), **restrict_kwargs
        )
    except Exception:
        logger.exception("mute failed")
        await message.reply_text("⚠️ Mute nahi ho paya.")
        return
    invalidate_member(message.chat.id, target.id)
    await message.reply_text(
        f"🔇 <b>{full_name(target)}</b> muted"
        + (f" for {minutes} min." if minutes else ".")
    )
    await _log(client, "MUTED", "🔇", message, target, reason)


@Client.on_message(filters.group & filters.command(["unmute"]), group=0)
async def unmute_cmd(client: Client, message):
    if not await _need(client, message, "can_restrict_members", "Ban users"):
        return
    target, reason = await resolve_target(client, message)
    if target is None:
        await message.reply_text("❗ Reply karke ya user id deke <code>/unmute</code> likho.")
        return
    try:
        await client.restrict_chat_member(message.chat.id, target.id, UNMUTE_PERMISSIONS)
    except Exception:
        logger.exception("unmute failed")
        await message.reply_text("⚠️ Unmute nahi ho paya.")
        return
    invalidate_member(message.chat.id, target.id)
    await message.reply_text(f"🔊 <b>{full_name(target)}</b> unmuted.")
    await _log(client, "UNMUTED", "🔊", message, target, reason)


# ==========================================================
# PROMOTE / DEMOTE
# ==========================================================
@Client.on_message(filters.group & filters.command(["promote"]), group=0)
async def promote_cmd(client: Client, message):
    if not await _need(client, message, "can_promote_members", "Add new admins"):
        return
    target, reason = await resolve_target(client, message)
    if not await _target_ok(client, message, target):
        return

    try:
        await client.promote_chat_member(
            message.chat.id, target.id, privileges=BASIC_PRIVILEGES
        )
    except Exception:
        logger.exception("promote failed")
        await message.reply_text("⚠️ Promote nahi ho paya — bot ko 'Add new admins' right do.")
        return

    invalidate_member(message.chat.id, target.id)
    await message.reply_text(
        f"⭐ <b>{full_name(target)}</b> promoted.\n\n"
        "Rights: pin messages, delete messages, invite users, manage video chat.\n"
        "Baaki sab off (ban, chat info change, promote, anonymous)."
    )
    await _log(client, "PROMOTED (basic rights)", "⭐", message, target, reason)


@Client.on_message(filters.group & filters.command(["demote"]), group=0)
async def demote_cmd(client: Client, message):
    if not await _need(client, message, "can_promote_members", "Add new admins"):
        return
    target, reason = await resolve_target(client, message)
    if target is None:
        await message.reply_text("❗ Reply karke ya user id deke <code>/demote</code> likho.")
        return
    try:
        await client.promote_chat_member(
            message.chat.id, target.id, privileges=NO_PRIVILEGES
        )
    except Exception:
        logger.exception("demote failed")
        await message.reply_text("⚠️ Demote nahi ho paya.")
        return
    invalidate_member(message.chat.id, target.id)
    await message.reply_text(f"⬇️ <b>{full_name(target)}</b> demoted (ab normal member hai).")
    await _log(client, "DEMOTED", "⬇️", message, target, reason)


# ==========================================================
# WARN COMMANDS
# ==========================================================
@Client.on_message(filters.group & filters.command(["warn"]), group=0)
async def warn_cmd(client: Client, message):
    if not await is_admin(client, message.chat.id, message.from_user.id) \
            and not await has_right(client, message.chat.id, message.from_user.id, "can_restrict_members"):
        await message.reply_text("🛡 Yeh command sirf admins ke liye hai.")
        return
    target, reason = await resolve_target(client, message)
    if not await _target_ok(client, message, target):
        return
    count, limit = await warn_user(
        client,
        message.chat.id,
        target,
        reason or "violated group rules",
        reply_to_message_id=message.reply_to_message.id if message.reply_to_message else None,
        admin_id=message.from_user.id,
        chat_title=message.chat.title,
    )
    if count < limit and message.reply_to_message is None:
        await client.send_message(message.chat.id, f"⚠️ Warn {count}/{limit} given to {full_name(target)}.")


@Client.on_message(filters.group & filters.command(["resetwarns", "clearwarns"]), group=0)
async def resetwarns_cmd(client: Client, message):
    if not await is_admin(client, message.chat.id, message.from_user.id):
        await message.reply_text("🛡 Sirf admins warns clear kar sakte hain.")
        return
    target, reason = await resolve_target(client, message)
    if target is None:
        await message.reply_text("❗ Reply karke ya user id deke likho.")
        return
    removed = await DB.reset_warns(message.chat.id, target.id)
    await message.reply_text(
        f"🧹 <b>{full_name(target)}</b> ke saare warns clear ({removed} hataye)."
    )
    await _log(client, f"WARNS CLEARED ({removed})", "🧹", message, target, reason)


# ==========================================================
# SETTINGS
# ==========================================================
@Client.on_message(filters.group & filters.command(["antilink", "antiflood", "nightlock"]), group=0)
async def toggle_cmd(client: Client, message):
    if not await is_admin(client, message.chat.id, message.from_user.id):
        await message.reply_text("🛡 Sirf admins settings badal sakte hain.")
        return
    key = message.command[0].lower()
    if len(message.command) < 2 or message.command[1].lower() not in ("on", "off"):
        current = await DB.get_setting(message.chat.id, key, 1)
        await message.reply_text(
            f"<b>{key}</b> abhi <b>{'ON' if current else 'OFF'}</b> hai.\n"
            f"Badalne ke liye: <code>/{key} on</code> ya <code>/{key} off</code>"
        )
        return
    value = 1 if message.command[1].lower() == "on" else 0
    await DB.set_setting(message.chat.id, key, value)
    await message.reply_text(f"✅ <b>{key}</b> → <b>{'ON' if value else 'OFF'}</b>")


@Client.on_message(filters.group & filters.command(["warnlimit"]), group=0)
async def warnlimit_cmd(client: Client, message):
    if not await is_admin(client, message.chat.id, message.from_user.id):
        await message.reply_text("🛡 Sirf admins.")
        return
    if len(message.command) < 2 or not message.command[1].isdigit():
        cur = await DB.get_setting(message.chat.id, "warn_limit", 3)
        await message.reply_text(f"Warn limit abhi <b>{cur}</b> hai.\n<code>/warnlimit 3</code>")
        return
    value = max(1, min(int(message.command[1]), 10))
    await DB.set_setting(message.chat.id, "warn_limit", value)
    await message.reply_text(f"✅ Warn limit → <b>{value}</b> (itne warns pe ban)")


@Client.on_message(filters.group & filters.command(["flood"]), group=0)
async def flood_cmd(client: Client, message):
    if not await is_admin(client, message.chat.id, message.from_user.id):
        await message.reply_text("🛡 Sirf admins.")
        return
    args = message.command[1:]
    if len(args) < 2 or not args[0].isdigit() or not args[1].isdigit():
        data = await DB.get_settings(message.chat.id)
        await message.reply_text(
            f"Flood limit: <b>{data['flood_limit']}</b> messages / <b>{data['flood_window']}</b> sec\n"
            "Badalne ke liye: <code>/flood 5 20</code>"
        )
        return
    limit, window = int(args[0]), int(args[1])
    await DB.set_setting(message.chat.id, "flood_limit", max(2, limit))
    await DB.set_setting(message.chat.id, "flood_window", max(3, window))
    await message.reply_text(f"✅ Flood → <b>{limit}</b> msgs / <b>{window}</b> sec")


@Client.on_message(filters.group & filters.command(["settings"]), group=0)
async def settings_cmd(client: Client, message):
    data = await DB.get_settings(message.chat.id)
    warns = await DB.count_warns(message.chat.id, message.from_user.id)
    locked = await DB.list_locked_words()
    filters_count = len(await DB.list_filters(message.chat.id))
    await message.reply_text(
        "<b>⚙️ Group settings</b>\n\n"
        f"Anti-link: <b>{'ON' if data['antilink'] else 'OFF'}</b>\n"
        f"Anti-flood: <b>{'ON' if data['antiflood'] else 'OFF'}</b> "
        f"({data['flood_limit']} msgs / {data['flood_window']}s)\n"
        f"Night lock: <b>{'ON' if data['nightlock'] else 'OFF'}</b> "
        f"({getattr(config, 'NIGHT_START_HOUR', 0)}:00 – {getattr(config, 'NIGHT_END_HOUR', 5)}:00 IST)\n"
        f"Warn limit: <b>{data['warn_limit']}</b> (3/3 = ban)\n\n"
        f"🔒 Locked words: <b>{len(locked)}</b>\n"
        f"🔎 Filters: <b>{filters_count}</b>\n"
        f"⚠️ Tumhare warns: <b>{warns}/{data['warn_limit']}</b>",
        disable_web_page_preview=True,
    )
