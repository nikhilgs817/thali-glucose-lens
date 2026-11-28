"""Glucose service: pulls Libre readings from LibreLinkUp into a local SQLite file.

Runs on your PC. Every few minutes it reads the last ~12 hours (graph) plus the
latest reading, and once an hour the ~14-day logbook, and stores each reading once.

LibreLinkUp's API is unofficial (reverse engineered by pylibrelinkup), so an
Abbott change can break it. Abbott says LibreLinkUp is not for dosing decisions.
"""
import argparse
import logging
import os
import sqlite3
import time
from pathlib import Path

from dotenv import load_dotenv
from pylibrelinkup import PyLibreLinkUp
from pylibrelinkup.api_url import APIUrl

HERE = Path(__file__).resolve().parent
log = logging.getLogger("glucose")

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    ts          TEXT PRIMARY KEY,  -- reading time as LibreLinkUp gives it (ISO 8601)
    factory_ts  TEXT,              -- sensor factory time (ISO 8601)
    mg_dl       REAL NOT NULL,
    is_high     INTEGER,
    is_low      INTEGER,
    trend       INTEGER,           -- 1 down fast .. 3 stable .. 5 up fast (latest reading only)
    source      TEXT               -- graph, logbook or latest
);
CREATE TABLE IF NOT EXISTS service_log (
    at      TEXT DEFAULT (datetime('now')),
    status  TEXT,
    detail  TEXT
);
"""


def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def save(db, measurements, source, trend=None):
    rows = [
        (
            m.timestamp.isoformat(),
            m.factory_timestamp.isoformat(),
            float(m.value_in_mg_per_dl or m.value),
            int(m.is_high),
            int(m.is_low),
            trend,
            source,
        )
        for m in measurements
    ]
    # A reading already stored keeps its first copy; the latest reading may add its trend.
    db.executemany(
        "INSERT INTO readings (ts, factory_ts, mg_dl, is_high, is_low, trend, source) "
        "VALUES (?,?,?,?,?,?,?) "
        "ON CONFLICT(ts) DO UPDATE SET trend = COALESCE(excluded.trend, readings.trend)",
        rows,
    )
    db.commit()
    return len(rows)


def connect():
    region = os.environ.get("LLU_REGION", "US").upper()
    client = PyLibreLinkUp(
        email=os.environ["LLU_EMAIL"],
        password=os.environ["LLU_PASSWORD"],
        api_url=APIUrl[region],
    )
    client.authenticate()
    patients = client.get_patients()
    if not patients:
        raise RuntimeError("This LibreLinkUp account follows nobody yet. Accept the invite first.")
    return client, patients[0]


def run(db_path, every_minutes, once):
    db = open_db(db_path)
    client, patient = None, None
    last_logbook = 0.0
    while True:
        wait = every_minutes * 60
        try:
            if client is None:
                client, patient = connect()
                log.info("Signed in to LibreLinkUp")
            n = save(db, client.graph(patient), "graph")
            latest = client.latest(patient)
            save(db, [latest], "latest", trend=int(latest.trend))
            if time.time() - last_logbook > 3600:
                n += save(db, client.logbook(patient), "logbook")
                last_logbook = time.time()
            log.info("Latest %s mg/dL at %s (%d readings checked)",
                     latest.value_in_mg_per_dl, latest.timestamp, n)
            db.execute("INSERT INTO service_log (status, detail) VALUES ('ok', ?)", (str(n),))
            db.commit()
        except Exception as error:  # keep running; sign in again next time
            retry = getattr(error, "retry_after", None)
            if retry:
                wait = max(wait, int(retry))
            log.warning("%s: %s", type(error).__name__, error)
            db.execute("INSERT INTO service_log (status, detail) VALUES ('error', ?)",
                       (f"{type(error).__name__}: {error}",))
            db.commit()
            client = None
        if once:
            return
        time.sleep(wait)


def main():
    load_dotenv(HERE / ".env")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=os.environ.get("GLUCOSE_DB", str(HERE / "glucose.db")))
    parser.add_argument("--every", type=float, default=5, help="minutes between checks")
    parser.add_argument("--once", action="store_true", help="check once and stop")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    run(args.db, args.every, args.once)


if __name__ == "__main__":
    main()
