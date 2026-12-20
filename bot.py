"""
bot.py
Entry point.

Chalane ka tarika:
    pip install -r requirements.txt
    python3 bot.py

Pehle config.py me API_ID, API_HASH, BOT_TOKEN, LOG_CHANNEL_ID, MAIN_CHAT_ID, OWNER_ID bhar do.
"""

import logging
import os
import sys

from pyrogram import Client, enums, idle

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
os.chdir(BASE_DIR)

import config                      # noqa: E402
from database import DB            # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)
LOGGER = logging.getLogger("epic-bot")


def _check_config():
    problems = []
    if not config.API_ID:
        problems.append("API_ID")
    if not config.API_HASH or "YOUR" in config.API_HASH:
        problems.append("API_HASH")
    if not config.BOT_TOKEN or "YOUR" in config.BOT_TOKEN:
        problems.append("BOT_TOKEN")
    if problems:
        LOGGER.error("config.py me ye values bharo: %s", ", ".join(problems))
        sys.exit(1)
    if not config.LOG_CHANNEL_ID:
        LOGGER.warning("LOG_CHANNEL_ID khali hai — log channel band rahega.")
    if not config.OWNER_ID:
        LOGGER.warning("OWNER_ID khali hai — DM /lock ke liye MAIN_CHAT_ID set karna zaroori hai.")


async def _boot(app: Client):
    async with app:
        await DB.init()
        me = await app.get_me()
        LOGGER.info("=" * 54)
        LOGGER.info(" Bot online  : @%s (%s)", me.username, me.id)
        LOGGER.info(" Log channel : %s", config.LOG_CHANNEL_ID or "off")
        LOGGER.info(" Main group  : %s", config.MAIN_CHAT_ID or "not set")
        LOGGER.info(" Warn limit  : %s  (3/3 = ban)", config.WARN_LIMIT)
        LOGGER.info(" Night lock  : %s:00 - %s:00 IST",
                    config.NIGHT_START_HOUR, config.NIGHT_END_HOUR)
        LOGGER.info("=" * 54)
        if config.LOG_CHANNEL_ID:
            try:
                await app.send_message(config.LOG_CHANNEL_ID, "✅ <b>Bot started</b> — log channel connected.")
            except Exception as e:
                LOGGER.error("LOG CHANNEL FAIL (%s): %s — bot ko log channel me admin banao "
                             "aur LOG_CHANNEL_ID check karo (-100...).", config.LOG_CHANNEL_ID, e)
        await idle()


def main():
    _check_config()

    app = Client(
        name="epic_mod_bot",
        api_id=config.API_ID,
        api_hash=config.API_HASH,
        bot_token=config.BOT_TOKEN,
        plugins=dict(root="plugins"),
        parse_mode=enums.ParseMode.HTML,
        workers=64,
        sleep_threshold=30,
    )

    app.run(_boot(app))


if __name__ == "__main__":
    main()
