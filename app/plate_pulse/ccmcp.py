"""ccmcp: the Command Center standard (cc/1) for a Python app, in one file, standard library only.

Every app gets two things from this file:

1. Control by Command Center: an MCP server with the nine cc_* tools (info, status, settings schema/get/set, jobs,
   job run/status, logs), built from what the app registers, plus any tools of its own. It speaks MCP over stdio
   and over streamable HTTP (POST /mcp, JSON answers). HTTP listens on 127.0.0.1 only and needs the app's token.
2. AI through AI Bridge: ask_ai() sends a prompt to the AI Bridge running on this PC with the app's own bridge
   token, so every call shows in the bridge console and counts against the app's budgets.

Command Center makes both tokens and keeps them in Windows Credential Manager:
  CommandCenter:mcp:<app id>       the token Command Center uses to call this app
  CommandCenter:aibridge:<app id>  the token this app uses to call AI Bridge
Environment variables CC_MCP_TOKEN and CC_AIBRIDGE_TOKEN override them (tests, Linux). Tokens never go in files.

Usage:
    server = CcServer("phoenix", "Phoenix", __version__)
    server.add_settings(groups, read=read_env, write=write_env)
    server.add_job("scan", "After-hours scan", run_scan, about="...", flags=["market_hours"])
    server.add_logs({"app": "logs/app.log"})
    server.set_status(status_fn)
    server.mount(fastapi_app)            # or server.serve_http(port) / server.serve_stdio()

Keep a copy of this file in each app (kits/ccmcp.py in the command-center repo is the original).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from collections import deque
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

KIT_VERSION = "1.0.0"
PROTOCOL = "cc/1"
MCP_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
FIELD_TYPES = ("text", "number", "switch", "choice", "secret", "path", "time", "list")
FLAGS = ("read_only", "restart", "confirm", "market_hours")
CC_TOOLS = ("cc_info", "cc_status", "cc_settings_schema", "cc_settings_get", "cc_settings_set", "cc_jobs",
            "cc_job_run", "cc_job_status", "cc_logs")
LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "WARNING": 30, "ERROR": 40, "CRITICAL": 50, "FATAL": 50}
AIBRIDGE_URL = "http://127.0.0.1:7070"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")


class ToolError(Exception):
    """A problem the caller should read; returned as an isError tool result, not a protocol error."""


# ---------------------------------------------------------------- tokens (Windows Credential Manager)

def read_credential(target: str) -> str | None:
    """A generic credential's secret (UTF-16, as Command Center writes it), or None. Windows only."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR)]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    pointer = ctypes.POINTER(CREDENTIAL)()
    if not advapi.CredReadW(target, 1, 0, ctypes.byref(pointer)):
        return None
    try:
        cred = pointer.contents
        if not cred.CredentialBlobSize:
            return None
        raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return raw.decode("utf-16-le").rstrip("\x00") or None
    finally:
        advapi.CredFree(pointer)


def mcp_token(app_id: str) -> str | None:
    return os.environ.get("CC_MCP_TOKEN") or read_credential(f"CommandCenter:mcp:{app_id}")


def aibridge_token(app_id: str) -> str | None:
    return os.environ.get("CC_AIBRIDGE_TOKEN") or read_credential(f"CommandCenter:aibridge:{app_id}")


# ---------------------------------------------------------------- US market hours (no tz database needed)

def _nth_sunday(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def eastern_now(now_utc: datetime | None = None) -> datetime:
    """New York local time (naive). DST: second Sunday of March to first Sunday of November, 2:00 local."""
    now = now_utc or datetime.now(UTC)
    start = datetime.combine(_nth_sunday(now.year, 3, 2), datetime.min.time(), UTC) + timedelta(hours=7)
    end = datetime.combine(_nth_sunday(now.year, 11, 1), datetime.min.time(), UTC) + timedelta(hours=6)
    offset = -4 if start <= now < end else -5
    return (now + timedelta(hours=offset)).replace(tzinfo=None)


def market_open(now_utc: datetime | None = None) -> bool:
    """9:30 to 16:00 ET, Monday to Friday. Exchange holidays are not known here, so they count as open (safe side)."""
    et = eastern_now(now_utc)
    minutes = et.hour * 60 + et.minute
    return et.weekday() < 5 and 9 * 60 + 30 <= minutes < 16 * 60


# ---------------------------------------------------------------- AI through AI Bridge

def ask_ai(app_id: str, prompt: str, *, system: str | None = None, provider: str = "auto", model: str | None = None,
           task: str | None = None, timeout_s: int = 240, base_url: str = AIBRIDGE_URL,
           progress: Callable[[str], None] | None = None) -> dict:
    """Ask AI Bridge and wait for the answer. Returns {"text", "provider", "model", "duration_ms"}.

    Raises ToolError with a readable reason (bridge not running, no token, refused, no answer in time).
    """
    token = aibridge_token(app_id)
    if not token:
        raise ToolError(f"{app_id} has no AI Bridge token yet. In Command Center open its page and choose "
                        "Connect to AI Bridge.")
    body = {"prompt": prompt, "mode": "async", "timeout_s": max(10, min(1800, int(timeout_s))),
            "provider": provider or "auto", "fallback": provider in (None, "", "auto"), "task": (task or app_id)[:80]}
    if system:
        body["system"] = system
    if model:
        body["model"] = model
    job = _bridge("POST", base_url, "/v1/ask", token, body)
    deadline = time.monotonic() + body["timeout_s"] + 60
    while job.get("status") in ("queued", "running"):
        if time.monotonic() > deadline:
            _bridge("DELETE", base_url, f"/v1/jobs/{job['id']}", token)
            raise ToolError(f"AI Bridge gave no answer in {body['timeout_s']} s.")
        if progress:
            progress(f"{job['status']} on {job.get('provider') or 'the queue'}")
        time.sleep(1.0)
        job = _bridge("GET", base_url, f"/v1/jobs/{job['id']}", token)
    if job.get("status") != "ok":
        raise ToolError(f"AI Bridge couldn't answer: {job.get('error') or job.get('status')}")
    return {"text": job.get("output") or "", "provider": job.get("provider"), "model": job.get("model"),
            "duration_ms": job.get("duration_ms")}


def _bridge(method: str, base_url: str, path: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json", "X-Bridge-Client": "ccmcp"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 127.0.0.1: never via a proxy
    try:
        with opener.open(req, timeout=20) as r:
            text = r.read().decode("utf-8") or "{}"
            return json.loads(text)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ToolError("AI Bridge refused this app's token. In Command Center, Connect to AI Bridge again.") from None
        try:
            msg = (json.loads(e.read().decode("utf-8")).get("error") or {}).get("message")
        except Exception:  # noqa: BLE001
            msg = None
        raise ToolError(f"AI Bridge refused the request: {msg or e.code}") from None
    except (urllib.error.URLError, OSError):
        raise ToolError(f"AI Bridge isn't running at {base_url}. Start it from Command Center.") from None


# ---------------------------------------------------------------- the server

def _field_schema(field: dict) -> dict:
    t = field.get("type", "text")
    if t == "number":
        return {"type": "number"}
    if t == "switch":
        return {"type": "boolean"}
    if t == "list":
        return {"type": "array", "items": {"type": "string"}}
    if t == "choice":
        return {"type": "string", "enum": [str(o) for o in field.get("options") or []]}
    return {"type": "string"}


def coerce(field: dict, value: Any) -> Any:
    """The value in the field's type, or ValueError with a readable reason."""
    t = field.get("type", "text")
    if t == "number":
        if isinstance(value, bool):
            raise ValueError("must be a number")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError("must be a number") from None
        for bound, test in (("min", lambda b: number < b), ("max", lambda b: number > b)):
            if field.get(bound) is not None and test(field[bound]):
                raise ValueError(f"must be {'at least' if bound == 'min' else 'at most'} {field[bound]}")
        return int(number) if number.is_integer() and field.get("integer", True) else number
    if t == "switch":
        if isinstance(value, bool):
            return value
        if str(value).strip().lower() in ("1", "true", "yes", "on"):
            return True
        if str(value).strip().lower() in ("0", "false", "no", "off", ""):
            return False
        raise ValueError("must be on or off")
    if t == "choice":
        options = [str(o) for o in field.get("options") or []]
        if str(value) not in options:
            raise ValueError("must be one of " + ", ".join(options))
        return str(value)
    if t == "list":
        if isinstance(value, str):
            value = [v.strip() for v in re.split(r"[,\n]", value) if v.strip()]
        if not isinstance(value, list):
            raise ValueError("must be a list")
        return [str(v) for v in value]
    if t == "time":
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(value)):
            raise ValueError("must be a time like 16:30")
        return str(value)
    if value is None:
        return ""
    return str(value)


class CcServer:
    def __init__(self, app_id: str, name: str, version: str, *, token: str | None | bool = True):
        """token=True reads the app's token from Credential Manager (or CC_MCP_TOKEN); a string sets it; None or
        False leaves HTTP closed (stdio still works, since only the process that started it can reach it)."""
        self.app_id, self.name, self.version = app_id, name, version
        self.token = mcp_token(app_id) if token is True else (token or None)
        self.started = datetime.now(UTC)
        self.groups: list[dict] = []
        self._read: Callable[[], dict] | None = None
        self._write: Callable[[dict], dict | None] | None = None
        self.jobs: dict[str, dict] = {}
        self.runs: dict[str, dict] = {}
        self._run_order: deque[str] = deque()
        self.log_sources: dict[str, Any] = {}
        self._status: Callable[[], dict] | None = None
        self.tools: dict[str, dict] = {}
        self.audit: Callable[[str, dict], None] | None = None
        self._lock = threading.Lock()

    # -- registration

    def add_settings(self, groups: list[dict], read: Callable[[], dict], write: Callable[[dict], dict | None]):
        """groups: [{"id", "label", "fields": [{"key", "label", "type", "default", "help", "options", "flags"}]}].
        read() returns {key: value}. write(changes) saves already-checked values and may return
        {"errors": {key: reason}, "restart": bool}."""
        for g in groups:
            for f in g["fields"]:
                if f.get("type", "text") not in FIELD_TYPES:
                    raise ValueError(f"{f['key']}: unknown type {f.get('type')}")
                bad = set(f.get("flags") or ()) - set(FLAGS)
                if bad:
                    raise ValueError(f"{f['key']}: unknown flags {sorted(bad)}")
        self.groups, self._read, self._write = groups, read, write

    def add_job(self, job_id: str, label: str, fn: Callable[[dict, Callable[[float, str], None]], Any], *,
                about: str = "", args: list[dict] | None = None, schedule: str | None = None,
                flags: Iterable[str] = (), last_run: Callable[[], dict | None] | None = None):
        """fn(arguments, progress) runs in its own thread; progress(fraction 0..1, message). Its return value
        (made JSON-safe) is the run's result; an exception fails the run with its message."""
        bad = set(flags) - set(FLAGS)
        if bad:
            raise ValueError(f"{job_id}: unknown flags {sorted(bad)}")
        self.jobs[job_id] = {"id": job_id, "label": label, "about": about, "args": args or [], "schedule": schedule,
                             "flags": list(flags), "fn": fn, "last_run": last_run}

    def add_logs(self, sources: dict[str, Any]):
        """{name: path, glob pattern (newest file wins) or a function returning lines}."""
        self.log_sources.update(sources)

    def set_status(self, fn: Callable[[], dict]):
        """fn() -> {"state": "ok"|"warn"|"down", "message": str, "vitals": [{"label", "value", "state"}]}."""
        self._status = fn

    def add_tool(self, name: str, description: str, fn: Callable[..., Any], input_schema: dict | None = None,
                 read_only: bool = True):
        if name.startswith("cc_"):
            raise ValueError("cc_ names are the standard's")
        self.tools[name] = {"name": name, "description": description, "fn": fn, "read_only": read_only,
                            "inputSchema": input_schema or {"type": "object", "properties": {}}}

    # -- the cc_* tools

    def _fields(self) -> dict[str, dict]:
        return {f["key"]: f for g in self.groups for f in g["fields"]}

    def cc_info(self) -> dict:
        has = [t for t in CC_TOOLS if t not in ("cc_settings_schema", "cc_settings_get", "cc_settings_set")
               or self.groups]
        return {"id": self.app_id, "name": self.name, "version": self.version, "protocol": PROTOCOL,
                "kit": KIT_VERSION, "tools": has, "own_tools": sorted(self.tools),
                "ai_bridge": bool(aibridge_token(self.app_id))}

    def cc_status(self) -> dict:
        s = dict(self._status()) if self._status else {"state": "ok", "message": "Running."}
        if s.get("state") not in ("ok", "warn", "down"):
            s["state"] = "warn"
        s.setdefault("message", "")
        s.setdefault("vitals", [])
        s["since"] = self.started.isoformat(timespec="seconds")
        s["running_jobs"] = [r["job"] for r in self.runs.values() if r["state"] == "running"]
        return s

    def cc_settings_schema(self) -> dict:
        groups = []
        for g in self.groups:
            fields = []
            for f in g["fields"]:
                item = {k: f[k] for k in ("key", "label", "type", "help", "options", "min", "max") if k in f}
                item.setdefault("label", f["key"])
                item.setdefault("type", "text")
                item["flags"] = list(f.get("flags") or [])
                if f.get("type") != "secret" and "default" in f:
                    item["default"] = f["default"]
                fields.append(item)
            groups.append({"id": g["id"], "label": g.get("label", g["id"]), "fields": fields})
        return {"groups": groups}

    def cc_settings_get(self) -> dict:
        if not self._read:
            raise ToolError(f"{self.name} has no settings here.")
        current = self._read() or {}
        values = {}
        for key, f in self._fields().items():
            v = current.get(key, f.get("default"))
            values[key] = {"set": bool(v)} if f.get("type") == "secret" else v
        return {"values": values}

    def cc_settings_set(self, changes: dict, confirm: bool = False, who: str = "") -> dict:
        if not self._write:
            raise ToolError(f"{self.name} has no settings here.")
        if not isinstance(changes, dict) or not changes:
            raise ToolError("changes must be an object of key: value")
        fields, ok, errors, needs = self._fields(), {}, {}, []
        for key, value in changes.items():
            f = fields.get(key)
            if f is None:
                errors[key] = "not a setting"
                continue
            flags = f.get("flags") or ()
            if "read_only" in flags:
                errors[key] = "read-only here"
                continue
            try:
                ok[key] = coerce(f, value)
            except ValueError as e:
                errors[key] = str(e)
                continue
            if "confirm" in flags or ("market_hours" in flags and market_open()):
                needs.append(key)
        if needs and not confirm:
            raise ToolError("These need confirm: true (ask the user first): " + ", ".join(needs) +
                            (". US markets are open." if any("market_hours" in (fields[k].get("flags") or ())
                                                            for k in needs) and market_open() else ""))
        restart = False
        if ok:
            result = self._write(dict(ok)) or {}
            for key, reason in (result.get("errors") or {}).items():
                errors[key] = reason
                ok.pop(key, None)
            restart = bool(result.get("restart")) or any("restart" in (fields[k].get("flags") or ()) for k in ok)
        self._audit("settings", {"applied": {k: ("set" if fields[k].get("type") == "secret" else v)
                                             for k, v in ok.items()}, "errors": errors, "who": who})
        return {"applied": sorted(ok), "errors": errors, "restart_needed": restart}

    def cc_jobs(self) -> dict:
        out = []
        for j in self.jobs.values():
            latest = self._latest(j["id"])
            last = self._public_run(latest) if latest else (j["last_run"]() if j["last_run"] else None)
            out.append({"id": j["id"], "label": j["label"], "about": j["about"], "args": j["args"],
                        "schedule": j["schedule"], "flags": j["flags"], "last_run": last,
                        "running": bool(latest and latest["state"] == "running")})
        return {"jobs": out}

    def cc_job_run(self, job: str, args: dict | None = None, confirm: bool = False, who: str = "") -> dict:
        j = self.jobs.get(job)
        if j is None:
            raise ToolError(f"No job {job!r}. Jobs: " + ", ".join(self.jobs))
        latest = self._latest(job)
        if latest and latest["state"] == "running":
            raise ToolError(f"{j['label']} is already running (run {latest['id']}).")
        if ("confirm" in j["flags"] or ("market_hours" in j["flags"] and market_open())) and not confirm:
            raise ToolError(f"{j['label']} needs confirm: true (ask the user first)" +
                            (", and US markets are open." if "market_hours" in j["flags"] and market_open() else "."))
        values, errors = {}, {}
        for f in j["args"]:
            if f["key"] in (args or {}):
                try:
                    values[f["key"]] = coerce(f, (args or {})[f["key"]])
                except ValueError as e:
                    errors[f["key"]] = str(e)
            elif "default" in f:
                values[f["key"]] = f["default"]
        if errors:
            raise ToolError("Bad arguments: " + "; ".join(f"{k} {v}" for k, v in errors.items()))
        run = {"id": uuid.uuid4().hex[:12], "job": job, "state": "running", "progress": 0.0, "message": "Starting",
               "result": None, "started": _now(), "finished": None, "log": deque(maxlen=200), "who": who}
        with self._lock:
            self.runs[run["id"]] = run
            self._run_order.append(run["id"])
            while len(self._run_order) > 100:
                self.runs.pop(self._run_order.popleft(), None)
        self._audit("job", {"job": job, "run": run["id"], "args": values, "who": who})
        threading.Thread(target=self._execute, args=(j, run, values), name=f"cc-job-{job}", daemon=True).start()
        return {"run": run["id"], "job": job, "state": "running"}

    def cc_job_status(self, run: str | None = None) -> dict:
        if run:
            r = self.runs.get(run)
            if r is None:
                raise ToolError(f"No run {run!r} (runs are kept in memory until {self.name} restarts).")
            return self._public_run(r, log=True)
        return {"runs": [self._public_run(r) for r in (self._latest(j) for j in self.jobs) if r]}

    def cc_logs(self, source: str | None = None, lines: int = 200, level: str | None = None,
                since: str | None = None) -> dict:
        if not self.log_sources:
            return {"sources": [], "lines": []}
        name = source or next(iter(self.log_sources))
        src = self.log_sources.get(name)
        if src is None:
            raise ToolError(f"No log {name!r}. Logs: " + ", ".join(self.log_sources))
        lines = max(1, min(2000, int(lines or 200)))
        raw = list(src()) if callable(src) else _tail(_resolve(src), lines * 4 if (level or since) else lines)
        minimum = LEVELS.get((level or "").upper(), 0)
        out = []
        for text in raw:
            stamp = _stamp(text)
            lvl = _level(text)
            if minimum and LEVELS.get(lvl or "", 0) < minimum:
                continue
            if since and stamp and stamp < since.replace("T", " ")[:19]:
                continue
            out.append({"time": stamp, "level": lvl, "text": text.rstrip("\r\n")})
        return {"sources": list(self.log_sources), "source": name, "lines": out[-lines:]}

    # -- runs

    def _latest(self, job_id: str) -> dict | None:
        for rid in reversed(self._run_order):
            r = self.runs.get(rid)
            if r and r["job"] == job_id:
                return r
        return None

    @staticmethod
    def _public_run(r: dict, log: bool = False) -> dict:
        out = {k: r[k] for k in ("id", "job", "state", "progress", "message", "result", "started", "finished")}
        if log:
            out["log"] = list(r["log"])
        return out

    def _execute(self, job: dict, run: dict, values: dict) -> None:
        def progress(fraction: float, message: str = "") -> None:
            run["progress"] = max(0.0, min(1.0, float(fraction)))
            if message:
                run["message"] = message
                run["log"].append(f"{_now()} {message}")
        try:
            result = job["fn"](values, progress)
            run["result"] = _jsonable(result)
            run["state"], run["progress"] = "ok", 1.0
            run["message"] = run["message"] if run["message"] != "Starting" else "Done"
        except Exception as e:  # noqa: BLE001
            run["state"], run["message"] = "failed", f"{type(e).__name__}: {e}"
            run["log"].append(traceback.format_exc(limit=8))
        finally:
            run["finished"] = _now()
            run["log"].append(f"{run['finished']} {run['state']}: {run['message']}")

    def _audit(self, kind: str, detail: dict) -> None:
        if self.audit:
            try:
                self.audit(kind, detail)
            except Exception:  # noqa: BLE001
                pass

    # -- MCP

    def tool_list(self) -> list[dict]:
        def tool(name, description, props=None, required=(), read_only=True):
            return {"name": name, "description": description,
                    "inputSchema": {"type": "object", "properties": props or {}, "required": list(required)},
                    "annotations": {"readOnlyHint": read_only, "destructiveHint": False, "openWorldHint": False}}
        listed = [
            tool("cc_info", f"{self.name}: id, version, the standard tools it has, its own tools."),
            tool("cc_status", f"{self.name}: state (ok, warn, down), one-line message and vitals."),
        ]
        if self.groups:
            setting_props = {k: _field_schema(f) for k, f in self._fields().items()}
            listed += [
                tool("cc_settings_schema", f"{self.name}: its settings, grouped, with types, help and flags."),
                tool("cc_settings_get", f"{self.name}: current settings. Secrets come back only as set or not set."),
                tool("cc_settings_set", f"Change {self.name}'s settings. Fields flagged confirm (or market_hours while "
                     "US markets are open) need confirm: true, which you must ask the user for first.",
                     {"changes": {"type": "object", "properties": setting_props},
                      "confirm": {"type": "boolean", "default": False}}, ["changes"], read_only=False),
            ]
        listed += [
            tool("cc_jobs", f"{self.name}: jobs that can be run, with schedule, arguments and last run."),
            tool("cc_job_run", f"Start one of {self.name}'s jobs. Flagged jobs need confirm: true (ask the user).",
                 {"job": {"type": "string", "enum": list(self.jobs)}, "args": {"type": "object"},
                  "confirm": {"type": "boolean", "default": False}}, ["job"], read_only=False),
            tool("cc_job_status", f"{self.name}: a run's state, progress, result and log; without run, the latest "
                 "run of each job.", {"run": {"type": "string"}}),
            tool("cc_logs", f"{self.name}: recent log lines.",
                 {"source": {"type": "string", "enum": list(self.log_sources)},
                  "lines": {"type": "integer", "default": 200}, "level": {"type": "string"},
                  "since": {"type": "string", "description": "ISO time; only lines at or after it"}}),
        ]
        for t in self.tools.values():
            listed.append({"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"],
                           "annotations": {"readOnlyHint": t["read_only"], "openWorldHint": False}})
        return listed

    def call_tool(self, name: str, arguments: dict | None, who: str = "") -> Any:
        a = dict(arguments or {})
        if name in CC_TOOLS:
            if name in ("cc_settings_set", "cc_job_run"):
                a["who"] = who
            return getattr(self, name)(**a)
        t = self.tools.get(name)
        if t is None:
            raise ToolError(f"{self.name} has no tool {name!r}.")
        return t["fn"](**a)

    def handle(self, msg: dict, who: str = "") -> dict | None:
        """One JSON-RPC message in, its answer out (None for notifications and responses)."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method is None or mid is None:
            return None
        try:
            if method == "initialize":
                asked = params.get("protocolVersion")
                return _result(mid, {
                    "protocolVersion": asked if asked in MCP_VERSIONS else MCP_VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": self.app_id, "title": self.name, "version": self.version},
                    "instructions": f"{self.name} on the Command Center standard ({PROTOCOL}). Never ask for or "
                                    "repeat secrets; flagged changes need the user's confirmation."})
            if method == "ping":
                return _result(mid, {})
            if method == "tools/list":
                return _result(mid, {"tools": self.tool_list()})
            if method == "tools/call":
                try:
                    value = _jsonable(self.call_tool(params.get("name"), params.get("arguments"), who))
                except ToolError as e:
                    return _result(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
                except TypeError as e:
                    return _result(mid, {"content": [{"type": "text", "text": f"Bad arguments: {e}"}], "isError": True})
                out = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}],
                       "isError": False}
                if isinstance(value, dict):
                    out["structuredContent"] = value
                return _result(mid, out)
            return _error(mid, -32601, f"Method not found: {method}")
        except Exception as e:  # noqa: BLE001
            return _error(mid, -32603, f"{type(e).__name__}: {e}")

    # -- transports

    def handle_http(self, method: str, headers: dict, body: bytes) -> tuple[int, dict, bytes]:
        """Streamable HTTP, JSON answers only. Returns (status, headers, body)."""
        h = {k.lower(): v for k, v in headers.items()}
        origin = h.get("origin")
        if origin and not any(origin.split("//", 1)[-1].split(":")[0].split("/")[0] == host.strip("[]")
                              or origin.split("//", 1)[-1].startswith(host) for host in LOCAL_HOSTS):
            return 403, {}, b'{"error":"origin not allowed"}'
        if method.upper() != "POST":
            return 405, {"Allow": "POST"}, b""
        if not self.token:
            return 503, {}, b'{"error":"no token set up; connect this app in Command Center"}'
        auth = h.get("authorization", "")
        if not (auth.startswith("Bearer ") and secrets.compare_digest(auth[7:].strip(), self.token)):
            return 401, {"WWW-Authenticate": "Bearer"}, b'{"error":"token required"}'
        try:
            msg = json.loads(body.decode("utf-8") or "null")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 400, {"Content-Type": "application/json"}, json.dumps(_error(None, -32700, "Parse error")).encode()
        answer = self.handle(msg, who=h.get("x-cc-caller", "http"))
        if answer is None:
            return 202, {}, b""
        out = {"Content-Type": "application/json"}
        if isinstance(msg, dict) and msg.get("method") == "initialize":
            out["Mcp-Session-Id"] = uuid.uuid4().hex
        return 200, out, json.dumps(answer, ensure_ascii=False, default=str).encode("utf-8")

    def serve_stdio(self, inp=None, out=None) -> None:
        inp, out = inp or sys.stdin, out or sys.stdout
        for line in inp:
            line = line.strip()
            if not line:
                continue
            try:
                answer = self.handle(json.loads(line), who="stdio")
            except json.JSONDecodeError:
                answer = _error(None, -32700, "Parse error")
            if answer is not None:
                out.write(json.dumps(answer, ensure_ascii=False, default=str) + "\n")
                out.flush()

    def serve_http(self, port: int, host: str = "127.0.0.1", path: str = "/mcp"):
        """A small HTTP server of its own, for apps without one. Returns the server (call .shutdown() to stop)."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        server = self

        class Handler(BaseHTTPRequestHandler):
            def _go(self):
                if self.path.split("?")[0] != path:
                    self.send_response(404)
                    self.end_headers()
                    return
                n = int(self.headers.get("Content-Length") or 0)
                status, headers, body = server.handle_http(self.command, dict(self.headers.items()),
                                                           self.rfile.read(n) if n else b"")
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_POST = do_GET = do_DELETE = _go

            def log_message(self, *a):  # quiet
                pass

        httpd = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=httpd.serve_forever, name="cc-mcp-http", daemon=True).start()
        return httpd

    def mount(self, app, path: str = "/mcp") -> None:
        """Adds the endpoint to a Starlette or FastAPI app (both share add_route)."""
        from starlette.concurrency import run_in_threadpool
        from starlette.responses import Response

        async def endpoint(request):
            body = await request.body()
            status, headers, out = await run_in_threadpool(self.handle_http, request.method,
                                                           dict(request.headers), body)
            return Response(out, status_code=status, headers=headers)

        app.add_route(path, endpoint, methods=["GET", "POST", "DELETE"])


# ---------------------------------------------------------------- helpers

def _result(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str)) if value is not None else None


def _resolve(src: Any) -> Path | None:
    p = Path(src)
    if any(c in str(src) for c in "*?"):
        files = sorted(p.parent.glob(p.name), key=lambda f: f.stat().st_mtime)
        return files[-1] if files else None
    return p if p.exists() else None


def _tail(path: Path | None, lines: int) -> list[str]:
    if path is None:
        return []
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size, block, data = f.tell(), 8192, b""
        while size > 0 and data.count(b"\n") <= lines:
            step = min(block, size)
            size -= step
            f.seek(size)
            data = f.read(step) + data
    return data.decode("utf-8", errors="replace").splitlines()[-lines:]


_STAMP = re.compile(r"(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)")
_LEVEL = re.compile(r"\b(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)\b")


def _stamp(text: str) -> str | None:
    m = _STAMP.search(text[:40])
    return m.group(1).replace("T", " ") if m else None


def _level(text: str) -> str | None:
    m = _LEVEL.search(text[:80])
    return m.group(1) if m else None


def new_token() -> str:
    return secrets.token_urlsafe(32)
