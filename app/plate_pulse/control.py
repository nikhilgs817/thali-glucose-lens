"""Plate & Pulse on the Command Center standard (cc/1): /mcp for Command Center and, through its hub, Claude.

Status (LibreLinkUp and the latest reading), settings (the LibreLinkUp sign-in in .env, the password only as set
or not set; the drink amounts in the database), one job (sync glucose now), the log, and one read tool (ask a
question about meals and readings). Command Center's token, and only from this PC: the server also answers the
paired iPhone on the network, so server.guard refuses /mcp from anywhere else.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

from . import __version__, libre
from .ccmcp import CcServer

REGIONS = ["US", "EU", "EU2", "DE", "FR", "JP", "AP", "AU", "AE", "CA", "LA"]
ENV_KEYS = ("LLU_EMAIL", "LLU_PASSWORD", "LLU_REGION")
DB_KEYS = ("water_goal", "glass_ml", "coffee_mg", "chai_mg")


def _env_file() -> Path:
    return Path(os.environ.get("PP_ENV_FILE") or Path(__file__).resolve().parents[1] / ".env")


def _read_env(path: Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _write_env(path: Path, changes: dict) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    if path.exists():
        shutil.copyfile(path, path.with_name(path.name + ".bak"))
    left = dict(changes)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and key in left:
            lines[i] = f"{key}={left.pop(key)}"
    lines += [f"{k}={v}" for k, v in left.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _number(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


def build(db, clock=datetime.now) -> CcServer:
    groups = [
        {"id": "libre", "label": "LibreLinkUp", "fields": [
            {"key": "LLU_EMAIL", "label": "Email", "type": "text", "flags": ["restart"],
             "help": "The LibreLinkUp account that follows your sensor."},
            {"key": "LLU_PASSWORD", "label": "Password", "type": "secret", "flags": ["restart"]},
            {"key": "LLU_REGION", "label": "Region", "type": "choice", "options": REGIONS, "default": "US",
             "flags": ["restart"]},
        ]},
        {"id": "drinks", "label": "Drinks", "fields": [
            {"key": "water_goal", "label": "Water goal (ml)", "type": "number", "min": 0, "max": 5000},
            {"key": "glass_ml", "label": "One glass (ml)", "type": "number", "min": 0, "max": 5000},
            {"key": "coffee_mg", "label": "Caffeine in a coffee (mg)", "type": "number", "min": 0, "max": 5000},
            {"key": "chai_mg", "label": "Caffeine in a chai (mg)", "type": "number", "min": 0, "max": 5000},
        ]},
    ]

    def read() -> dict:
        env = {**_read_env(_env_file()), **{k: os.environ[k] for k in ENV_KEYS if os.environ.get(k)}}
        stored = db.settings()
        return {**{k: env.get(k, "US" if k == "LLU_REGION" else "") for k in ENV_KEYS},
                **{k: _number(stored.get(k)) for k in DB_KEYS}}

    def write(changes: dict) -> dict:
        env = {k: v for k, v in changes.items() if k in ENV_KEYS}
        for k, v in changes.items():
            if k in DB_KEYS:
                db.set_setting(k, v)
        if env:
            _write_env(_env_file(), env)
        return {"restart": bool(env)}

    def status() -> dict:
        state = dict(libre.STATE)
        latest = db.latest_reading()
        vitals = [{"label": "LibreLinkUp", "value": state.get("status", "off"),
                   "state": {"ok": "ok", "error": "warn", "connecting": "ok"}.get(state.get("status"), "warn")}]
        if latest:
            age = round((clock() - datetime.fromisoformat(latest["ts"])).total_seconds() / 60)
            vitals.append({"label": "Latest reading", "value": f"{round(latest['mg_dl'])} mg/dL, {age} min ago",
                           "state": "ok" if age <= 30 else "warn"})
        bad = state.get("status") in ("error", "off")
        return {"state": "warn" if bad else "ok", "message": state.get("detail") or "Running.", "vitals": vitals}

    def sync(_args, progress) -> dict:
        if not (os.environ.get("LLU_EMAIL") and os.environ.get("LLU_PASSWORD")):
            raise RuntimeError("LibreLinkUp isn't set up: add the email and password in Settings, then restart.")
        progress(0.2, "Signing in to LibreLinkUp")
        client, patient = libre._connect()
        progress(0.6, "Reading the last 12 hours")
        n = libre._save(db, client.graph(patient), "graph")
        latest = client.latest(patient)
        n += libre._save(db, [latest], "latest", trend=int(latest.trend))
        libre.STATE.update(status="ok", detail=f"{n} readings checked", last_ok=datetime.now().timestamp())
        return {"readings": n}

    def ask(question: str) -> dict:
        from .ask import answer

        return {"answer": answer(db, question, clock())}

    server = CcServer("plate-pulse", "Plate & Pulse", __version__)
    server.add_settings(groups, read=read, write=write)
    server.add_job("sync_glucose", "Sync glucose now", sync,
                   about="Reads the latest LibreLinkUp readings now instead of waiting for the next 5-minute check.")
    server.add_logs({"plate-pulse": str(Path(db.path).parent / "plate-pulse.log")})
    server.set_status(status)
    server.add_tool("ask", "Ask about meals, doses, drinks and glucose, as the app's own Ask box does.", ask,
                    {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]})
    return server
