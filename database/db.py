"""
database/db.py
Poora SQLite layer (aiosqlite). Har call apni connection kholti hai,
isliye koi "database is locked" drama nahi hota.
"""

import json
import logging
import os
import time

import aiosqlite

import config

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id      INTEGER PRIMARY KEY,
    first_name   TEXT,
    username     TEXT,
    dm_open      INTEGER DEFAULT 0,
    created_at   REAL
);

CREATE TABLE IF NOT EXISTS chats (
    chat_id      INTEGER PRIMARY KEY,
    title        TEXT,
    username     TEXT,
    added_at     REAL
);

CREATE TABLE IF NOT EXISTS chat_members (
    chat_id      INTEGER,
    user_id      INTEGER,
    joined_at    REAL,
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS warns (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id       INTEGER NOT NULL,
    user_id       INTEGER NOT NULL,
    user_name     TEXT,
    chat_title    TEXT,
    reason        TEXT,
    admin_id      INTEGER DEFAULT 0,
    created_at    REAL
);

CREATE TABLE IF NOT EXISTS filters (
    chat_id        INTEGER NOT NULL,
    trigger        TEXT NOT NULL,
    file_chat_id   INTEGER,
    file_msg_id    INTEGER,
    msg_type       TEXT,
    caption        TEXT,
    text_content   TEXT,
    created_by     INTEGER,
    created_at     REAL,
    PRIMARY KEY (chat_id, trigger)
);

CREATE TABLE IF NOT EXISTS locked_words (
    word         TEXT PRIMARY KEY,
    added_by     INTEGER,
    added_at     REAL
);

CREATE TABLE IF NOT EXISTS settings (
    chat_id       INTEGER PRIMARY KEY,
    antilink      INTEGER DEFAULT 1,
    antiflood     INTEGER DEFAULT 1,
    nightlock     INTEGER DEFAULT 1,
    warn_limit    INTEGER DEFAULT 3,
    flood_limit   INTEGER DEFAULT 5,
    flood_window  INTEGER DEFAULT 20
);
"""

DEFAULT_SETTINGS = {
    "antilink": getattr(config, "ANTILINK_DEFAULT", 1),
    "antiflood": 1,
    "nightlock": 1,
    "warn_limit": getattr(config, "WARN_LIMIT", 3),
    "flood_limit": getattr(config, "FLOOD_LIMIT", 5),
    "flood_window": getattr(config, "FLOOD_WINDOW", 20),
}


class Database:
    def __init__(self, path: str = None):
        self.path = path or getattr(config, "DB_PATH", "epic_bot.db")
        # chhota cache: har message pe DB hit na ho
        self._settings_cache: dict = {}
        self._locked_cache = (0.0, [])

    # ------------------------------------------------ low level
    async def init(self):
        async with aiosqlite.connect(self.path) as conn:
            await conn.executescript(SCHEMA)
            await conn.commit()
        await self._import_store()
        logger.info("Database ready: %s", self.path)

    # ------------------------------------------------ repo store (data/store.json)
    # Filters aur locked words repo ki JSON file me bhi save hote hain.
    # Startup pe file se DB me wapas load hote hain, isliye redeploy pe nahi jaate.
    @property
    def store_path(self):
        return getattr(config, "STORE_PATH", "") or (os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "store.json"))

    async def _import_store(self):
        try:
            with open(self.store_path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return
        except Exception:
            logger.exception("store.json read failed")
            return
        async with aiosqlite.connect(self.path) as conn:
            for w in data.get("locked_words", []):
                await conn.execute(
                    "INSERT OR IGNORE INTO locked_words (word, added_by, added_at) VALUES (?,?,?)",
                    (w["word"], w.get("added_by", 0), w.get("added_at", time.time())))
            cols = ["chat_id", "trigger", "file_chat_id", "file_msg_id", "msg_type",
                    "caption", "text_content", "created_by", "created_at"]
            for r in data.get("filters", []):
                await conn.execute(
                    f"INSERT OR IGNORE INTO filters ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})",
                    [r.get(c) for c in cols])
            await conn.commit()
        logger.info("Loaded filters/locked words from %s", self.store_path)

    async def _export_store(self):
        try:
            words = [dict(r) for r in await self._fetchall(
                "SELECT word, added_by, added_at FROM locked_words ORDER BY word")]
            fl = [dict(r) for r in await self._fetchall(
                "SELECT * FROM filters ORDER BY chat_id, trigger")]
            os.makedirs(os.path.dirname(self.store_path), exist_ok=True)
            tmp = self.store_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"locked_words": words, "filters": fl}, f,
                          ensure_ascii=False, indent=1)
            os.replace(tmp, self.store_path)
        except Exception:
            logger.exception("store.json write failed")

    async def _fetchone(self, sql, params=()):
        async with aiosqlite.connect(self.path) as conn:
            conn.row_factory = aiosqlite.Row
            async with conn.execute(sql, params) as cur:
                return await cur.fetchone()

    async def _fetchall(self, sql, params=()):
        async with aiosqlite.connect(self.path) as conn:
            conn.row_factory = aiosqlite.Row
            async with conn.execute(sql, params) as cur:
                return await cur.fetchall()

    async def _execute(self, sql, params=()):
        async with aiosqlite.connect(self.path) as conn:
            cur = await conn.execute(sql, params)
            await conn.commit()
            return cur.lastrowid

    # ------------------------------------------------ users / chats
    async def save_user(self, user_id, first_name=None, username=None, dm_open=None):
        now = time.time()
        row = await self._fetchone("SELECT user_id, dm_open FROM users WHERE user_id=?", (user_id,))
        if row is None:
            await self._execute(
                "INSERT INTO users (user_id, first_name, username, dm_open, created_at) VALUES (?,?,?,?,?)",
                (user_id, first_name, username, 1 if dm_open else 0, now),
            )
            return
        if dm_open is None:
            await self._execute(
                "UPDATE users SET first_name=?, username=? WHERE user_id=?",
                (first_name, username, user_id),
            )
        else:
            await self._execute(
                "UPDATE users SET first_name=?, username=?, dm_open=? WHERE user_id=?",
                (first_name, username, 1 if dm_open else 0, user_id),
            )

    async def dm_open(self, user_id) -> bool:
        row = await self._fetchone("SELECT dm_open FROM users WHERE user_id=?", (user_id,))
        return bool(row and row["dm_open"])

    async def save_chat(self, chat_id, title=None, username=None):
        exists = await self._fetchone("SELECT chat_id FROM chats WHERE chat_id=?", (chat_id,))
        if exists:
            await self._execute(
                "UPDATE chats SET title=?, username=? WHERE chat_id=?",
                (title, username, chat_id),
            )
        else:
            await self._execute(
                "INSERT INTO chats (chat_id, title, username, added_at) VALUES (?,?,?,?)",
                (chat_id, title, username, time.time()),
            )

    async def add_member(self, chat_id, user_id, joined_at=None):
        await self._execute(
            "INSERT OR IGNORE INTO chat_members (chat_id, user_id, joined_at) VALUES (?,?,?)",
            (chat_id, user_id, joined_at or time.time()),
        )

    async def get_join_date(self, chat_id, user_id):
        row = await self._fetchone(
            "SELECT joined_at FROM chat_members WHERE chat_id=? AND user_id=?",
            (chat_id, user_id),
        )
        return row["joined_at"] if row else None

    # ------------------------------------------------ warns
    async def add_warn(self, chat_id, user_id, user_name, chat_title, reason, admin_id=0):
        now = time.time()
        warn_id = await self._execute(
            "INSERT INTO warns (chat_id, user_id, user_name, chat_title, reason, admin_id, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (chat_id, user_id, user_name, chat_title, reason, admin_id or 0, now),
        )
        count = await self.count_warns(chat_id, user_id)
        return warn_id, count

    async def count_warns(self, chat_id, user_id) -> int:
        row = await self._fetchone(
            "SELECT COUNT(*) AS c FROM warns WHERE chat_id=? AND user_id=?",
            (chat_id, user_id),
        )
        return int(row["c"]) if row else 0

    async def get_warn(self, warn_id):
        return await self._fetchone("SELECT * FROM warns WHERE id=?", (warn_id,))

    async def get_last_warn(self, chat_id, user_id):
        return await self._fetchone(
            "SELECT * FROM warns WHERE chat_id=? AND user_id=? ORDER BY id DESC LIMIT 1",
            (chat_id, user_id),
        )

    async def reset_warns(self, chat_id, user_id) -> int:
        count = await self.count_warns(chat_id, user_id)
        await self._execute(
            "DELETE FROM warns WHERE chat_id=? AND user_id=?", (chat_id, user_id)
        )
        return count

    # ------------------------------------------------ filters
    async def set_filter(self, chat_id, trigger, file_chat_id=None, file_msg_id=None,
                         msg_type="text", caption=None, text_content=None, created_by=0):
        await self._execute(
            "INSERT INTO filters (chat_id, trigger, file_chat_id, file_msg_id, msg_type,"
            " caption, text_content, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(chat_id, trigger) DO UPDATE SET"
            " file_chat_id=excluded.file_chat_id, file_msg_id=excluded.file_msg_id,"
            " msg_type=excluded.msg_type, caption=excluded.caption,"
            " text_content=excluded.text_content, created_by=excluded.created_by,"
            " created_at=excluded.created_at",
            (chat_id, trigger, file_chat_id, file_msg_id, msg_type,
             caption, text_content, created_by or 0, time.time()),
        )
        await self._export_store()

    async def get_filter(self, chat_id, trigger):
        return await self._fetchone(
            "SELECT * FROM filters WHERE chat_id=? AND trigger=?",
            (chat_id, trigger),
        )

    async def list_filters(self, chat_id):
        return await self._fetchall(
            "SELECT * FROM filters WHERE chat_id=? ORDER BY trigger", (chat_id,)
        )

    async def delete_filter(self, chat_id, trigger) -> bool:
        row = await self.get_filter(chat_id, trigger)
        if not row:
            return False
        await self._execute(
            "DELETE FROM filters WHERE chat_id=? AND trigger=?", (chat_id, trigger)
        )
        await self._export_store()
        return True

    # ------------------------------------------------ locked words
    async def add_locked_word(self, word, added_by=0) -> bool:
        self._locked_cache = (0.0, [])
        row = await self._fetchone("SELECT word FROM locked_words WHERE word=?", (word.lower(),))
        if row:
            return False
        await self._execute(
            "INSERT INTO locked_words (word, added_by, added_at) VALUES (?,?,?)",
            (word.lower(), added_by or 0, time.time()),
        )
        await self._export_store()
        return True

    async def remove_locked_word(self, word) -> bool:
        self._locked_cache = (0.0, [])
        row = await self._fetchone("SELECT word FROM locked_words WHERE word=?", (word.lower(),))
        if not row:
            return False
        await self._execute("DELETE FROM locked_words WHERE word=?", (word.lower(),))
        await self._export_store()
        return True

    async def list_locked_words(self):
        ts, cached = self._locked_cache
        if time.time() - ts < 10:
            return cached
        rows = await self._fetchall("SELECT word FROM locked_words ORDER BY word")
        words = [r["word"] for r in rows]
        self._locked_cache = (time.time(), words)
        return words

    # ------------------------------------------------ settings
    async def _ensure_settings(self, chat_id):
        await self._execute(
            "INSERT OR IGNORE INTO settings (chat_id, antilink, antiflood, nightlock,"
            " warn_limit, flood_limit, flood_window) VALUES (?,?,?,?,?,?,?)",
            (chat_id, DEFAULT_SETTINGS["antilink"], DEFAULT_SETTINGS["antiflood"],
             DEFAULT_SETTINGS["nightlock"], DEFAULT_SETTINGS["warn_limit"],
             DEFAULT_SETTINGS["flood_limit"], DEFAULT_SETTINGS["flood_window"]),
        )

    async def get_settings(self, chat_id) -> dict:
        hit = self._settings_cache.get(chat_id)
        if hit and time.time() - hit[0] < 15:
            return dict(hit[1])
        await self._ensure_settings(chat_id)
        row = await self._fetchone("SELECT * FROM settings WHERE chat_id=?", (chat_id,))
        data = dict(row) if row else dict(DEFAULT_SETTINGS)
        self._settings_cache[chat_id] = (time.time(), data)
        return dict(data)

    async def get_setting(self, chat_id, key, default=None):
        data = await self.get_settings(chat_id)
        return data.get(key, default)

    async def set_setting(self, chat_id, key, value):
        if key not in ("antilink", "antiflood", "nightlock",
                       "warn_limit", "flood_limit", "flood_window"):
            raise ValueError(f"Unknown setting: {key}")
        await self._ensure_settings(chat_id)
        await self._execute(
            f"UPDATE settings SET {key}=? WHERE chat_id=?", (value, chat_id)
        )
        self._settings_cache.pop(chat_id, None)
