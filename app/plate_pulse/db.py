"""One SQLite file holds everything: Libre readings, meals, insulin, drinks and settings.

Times are stored as local wall-clock time, "YYYY-MM-DDTHH:MM:SS", the same way
LibreLinkUp reports readings, so the two line up without time zone maths.
"""
import secrets
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    ts          TEXT PRIMARY KEY,
    factory_ts  TEXT,
    mg_dl       REAL NOT NULL,
    is_high     INTEGER,
    is_low      INTEGER,
    trend       INTEGER,
    source      TEXT
);
CREATE TABLE IF NOT EXISTS service_log (
    at      TEXT DEFAULT (datetime('now')),
    status  TEXT,
    detail  TEXT
);
CREATE TABLE IF NOT EXISTS meals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,          -- when you ate
    slot        TEXT NOT NULL,          -- Breakfast, Lunch, Dinner or Snack
    photo       TEXT,                   -- file name under data/photos
    dish        TEXT,
    carbs       REAL,
    protein     REAL,
    portion     REAL DEFAULT 1,
    status      TEXT NOT NULL DEFAULT 'dish',   -- dish, dose, watch (done is worked out from the time)
    dose_units  REAL,                   -- Humalog you logged with this meal, NULL if none
    source      TEXT,                   -- phone or pc
    created     TEXT,
    deleted     INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS doses (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at       TEXT NOT NULL,
    insulin  TEXT NOT NULL,             -- Humalog or Tresiba
    units    REAL NOT NULL,
    meal_id  INTEGER,
    source   TEXT,
    deleted  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS drinks (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at       TEXT NOT NULL,
    kind     TEXT NOT NULL,             -- coffee or water
    type     TEXT,                      -- Filter coffee, Chai ...
    mg       REAL DEFAULT 0,
    deleted  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS custom_dishes (
    name     TEXT PRIMARY KEY,
    slot     TEXT,
    carbs    REAL,
    protein  REAL
);
CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT
);
CREATE INDEX IF NOT EXISTS meals_at ON meals(at);
CREATE INDEX IF NOT EXISTS doses_at ON doses(at);
CREATE INDEX IF NOT EXISTS drinks_at ON drinks(at);
"""

DEFAULTS = {
    "water_goal": "8",
    "glass_ml": "250",
    "coffee_mg": "80",
    "chai_mg": "40",
}

_lock = threading.Lock()


def iso(dt):
    return dt.replace(microsecond=0).isoformat()


def parse(ts):
    return datetime.fromisoformat(ts)


class DB:
    """A small wrapper. SQLite is shared by the web server and the Libre poller thread."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=15)
        self.conn.row_factory = sqlite3.Row
        with _lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.executescript(SCHEMA)
            for k, v in DEFAULTS.items():
                self.conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
            self.conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('phone_key', ?)",
                              (secrets.token_urlsafe(9),))
            self.conn.commit()

    def q(self, sql, args=()):
        with _lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def run(self, sql, args=()):
        with _lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    def many(self, sql, rows):
        with _lock:
            self.conn.executemany(sql, rows)
            self.conn.commit()

    # settings
    def settings(self):
        return {r["key"]: r["value"] for r in self.q("SELECT key, value FROM settings")}

    def setting(self, key, default=None):
        r = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        return r["value"] if r else default

    def set_setting(self, key, value):
        self.run("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))

    # readings
    def readings(self, start, end):
        rows = self.q("SELECT ts, mg_dl FROM readings WHERE ts >= ? AND ts <= ? ORDER BY ts",
                      (iso(start), iso(end)))
        return [(parse(r["ts"]), r["mg_dl"]) for r in rows]

    def latest_reading(self):
        return self.one("SELECT ts, mg_dl, trend FROM readings ORDER BY ts DESC LIMIT 1")
