"""Background thread that pulls Libre readings from LibreLinkUp every few minutes.

Same logic as glucose-service/glucose_service.py, running inside the app so there is
one thing to start. Your LibreLinkUp email and password stay in the .env file on this PC.
"""
import logging
import os
import threading
import time

log = logging.getLogger("libre")

STATE = {"status": "off", "detail": "LibreLinkUp isn't set up yet", "last_ok": None}


def _save(db, measurements, source, trend=None):
    rows = [(m.timestamp.replace(microsecond=0).isoformat(), m.factory_timestamp.replace(microsecond=0).isoformat(),
             float(m.value_in_mg_per_dl or m.value), int(m.is_high), int(m.is_low), trend, source)
            for m in measurements]
    db.many("INSERT INTO readings (ts, factory_ts, mg_dl, is_high, is_low, trend, source) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(ts) DO UPDATE SET trend = COALESCE(excluded.trend, readings.trend)", rows)
    return len(rows)


def _connect():
    from pylibrelinkup import PyLibreLinkUp
    from pylibrelinkup.api_url import APIUrl

    region = os.environ.get("LLU_REGION", "US").upper()
    client = PyLibreLinkUp(email=os.environ["LLU_EMAIL"], password=os.environ["LLU_PASSWORD"], api_url=APIUrl[region])
    client.authenticate()
    patients = client.get_patients()
    if not patients:
        raise RuntimeError("This LibreLinkUp account follows nobody yet. Accept the invite in the LibreLinkUp app first.")
    return client, patients[0]


def poll_forever(db, every_minutes=5):
    client = patient = None
    last_logbook = 0.0
    while True:
        wait = every_minutes * 60
        try:
            if client is None:
                STATE.update(status="connecting", detail="Signing in to LibreLinkUp")
                client, patient = _connect()
            n = _save(db, client.graph(patient), "graph")
            latest = client.latest(patient)
            _save(db, [latest], "latest", trend=int(latest.trend))
            if time.time() - last_logbook > 3600:
                n += _save(db, client.logbook(patient), "logbook")
                last_logbook = time.time()
            STATE.update(status="ok", detail=f"{n} readings checked", last_ok=time.time())
            db.run("INSERT INTO service_log (status, detail) VALUES ('ok', ?)", (str(n),))
        except Exception as error:  # keep going; sign in again next time
            retry = getattr(error, "retry_after", None)
            if retry:
                wait = max(wait, int(retry))
            msg = f"{type(error).__name__}: {error}"
            log.warning(msg)
            STATE.update(status="error", detail=msg[:300])
            db.run("INSERT INTO service_log (status, detail) VALUES ('error', ?)", (msg[:500],))
            client = None
        time.sleep(wait)


def start(db):
    if not (os.environ.get("LLU_EMAIL") and os.environ.get("LLU_PASSWORD")):
        STATE.update(status="off", detail="Add your LibreLinkUp email and password to the .env file, then restart the app")
        return None
    t = threading.Thread(target=poll_forever, args=(db,), daemon=True, name="libre")
    t.start()
    return t
