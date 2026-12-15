"""The Plate & Pulse web server. The desktop window and the iPhone page both talk to it.

The PC opens it at http://localhost:8765. Your iPhone opens http://<this PC>:8765/phone
on the same Wi-Fi, with a private key in the link so nobody else on the network can post.
"""
import io
import logging
import os
import socket
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ask as ask_mod
from . import libre
from .db import DB, iso, parse
from .dishes import SLOTS, all_dishes, find, slot_for
from .stats import fmt_time, insights, meal_response, with_response

log = logging.getLogger("server")
HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
PORT = 8765

try:  # iPhone photos can arrive as HEIC
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:  # pragma: no cover
    pass
from PIL import Image, ImageOps  # noqa: E402


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; this just picks the Wi-Fi address
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def create_app(data_dir, start_libre=True, clock=None):
    data_dir = Path(data_dir)
    photos = data_dir / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    db = DB(data_dir / "plate-pulse.db")
    now = clock or datetime.now
    app = FastAPI(title="Plate & Pulse", docs_url=None, redoc_url=None)
    app.state.db = db
    if start_libre:
        libre.start(db)

    key = db.setting("phone_key")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        local = bool(request.client) and request.client.host in ("127.0.0.1", "::1")
        if (path.startswith("/api") or path.startswith("/photos")) and not local:
            given = request.headers.get("x-pp-key") or request.query_params.get("k")
            if given != key:
                return JSONResponse({"error": "This device isn't paired. Scan the code in Settings on your PC."}, 401)
        if path.startswith("/api/connect") and not local:
            return JSONResponse({"error": "Only on the PC"}, 403)
        if path == "/mcp" and not local:            # Command Center's control endpoint: this PC only
            return JSONResponse({"error": "Only on the PC"}, 403)
        return await call_next(request)

    from .control import build as build_control

    build_control(db, now).mount(app, "/mcp")     # Command Center (cc/1): its token, this PC only
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", response_class=HTMLResponse)
    def desktop():
        return FileResponse(STATIC / "index.html")

    @app.get("/phone", response_class=HTMLResponse)
    def phone():
        return FileResponse(STATIC / "phone.html")

    @app.get("/manifest.webmanifest")
    def manifest(k: str = ""):
        start = "/phone" + (f"?k={k}" if k == key else "")
        return JSONResponse({"name": "Plate & Pulse", "short_name": "Plate & Pulse", "start_url": start,
                             "display": "standalone", "background_color": "#E8ECF2", "theme_color": "#FFC700",
                             "icons": [{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                                       {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"}]},
                            media_type="application/manifest+json")

    @app.get("/photos/{name}")
    def photo(name: str):
        p = photos / Path(name).name
        if not p.exists():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "max-age=86400"})

    # ---------- state ----------

    def suggestions(slot, limit=6):
        rows = db.q("SELECT dish, COUNT(*) AS n FROM meals WHERE deleted = 0 AND dish IS NOT NULL AND slot = ? "
                    "AND at >= ? GROUP BY dish ORDER BY n DESC LIMIT ?", (slot, iso(now() - timedelta(days=60)), limit))
        out = [r["dish"] for r in rows]
        for d in all_dishes(db).values():
            if len(out) >= limit:
                break
            if d["slot"] == slot and d["name"] not in out and not d["own"]:
                out.append(d["name"])
        return out

    def last_dose_for(dish):
        if not dish:
            return None
        r = db.one("SELECT dose_units FROM meals WHERE deleted = 0 AND dish = ? AND dose_units IS NOT NULL "
                   "ORDER BY at DESC LIMIT 1", (dish,))
        return r["dose_units"] if r else None

    def meal_out(m, t):
        at = parse(m["at"])
        d = dict(m)
        d["time"] = fmt_time(at)
        d["photo_url"] = f"/photos/{m['photo']}" if m["photo"] else None
        d["thumb_url"] = f"/photos/thumb-{m['photo']}" if m["photo"] else None
        if m["status"] in ("watch", "done"):
            d["response"] = meal_response(db, at, t)
            d["watch_left"] = max(0, round((at + timedelta(minutes=180) - t).total_seconds() / 60))
        if m["status"] == "dish":
            d["suggestions"] = suggestions(m["slot"])
        if m["status"] == "dose":
            d["last_dose"] = last_dose_for(m["dish"])
            base = find(db, m["dish"])
            d["serving"] = base["serving"] if base else None
        return d

    def todays_meals(t):
        start = t.replace(hour=0, minute=0, second=0, microsecond=0)
        rows = db.q("SELECT * FROM meals WHERE deleted = 0 AND (at >= ? OR (status IN ('dish', 'dose') AND at >= ?) "
                    "OR (status = 'watch' AND at >= ?)) ORDER BY at DESC",
                    (iso(start), iso(t - timedelta(hours=24)), iso(t - timedelta(minutes=180))))
        rows = with_response(db, rows, t)
        return [meal_out(m, t) for m in rows]

    @app.get("/api/state")
    def state():
        t = now()
        start = t.replace(hour=0, minute=0, second=0, microsecond=0)
        latest = db.latest_reading()
        glucose = None
        if latest:
            pts = db.readings(t - timedelta(hours=6), t)
            ts = parse(latest["ts"])
            trend = latest["trend"]
            if trend is None and len(pts) >= 2:
                a, b = pts[-min(4, len(pts))], pts[-1]
                mins = max(1, (b[0] - a[0]).total_seconds() / 60)
                slope = (b[1] - a[1]) / mins
                trend = 5 if slope > 2 else 4 if slope > 1 else 1 if slope < -2 else 2 if slope < -1 else 3
            glucose = {"mg": round(latest["mg_dl"]), "ts": latest["ts"], "trend": trend,
                       "age_min": round((t - ts).total_seconds() / 60),
                       "points": [[iso(p[0]), round(p[1])] for p in pts]}
        doses = db.q("SELECT * FROM doses WHERE deleted = 0 AND at >= ? ORDER BY at DESC", (iso(start),))
        last = {}
        for ins in ("Humalog", "Tresiba"):
            last[ins] = db.one("SELECT * FROM doses WHERE deleted = 0 AND insulin = ? ORDER BY at DESC LIMIT 1", (ins,))
        drinks = db.q("SELECT * FROM drinks WHERE deleted = 0 AND at >= ? ORDER BY at", (iso(start),))
        s = db.settings()
        return {"now": iso(t), "glucose": glucose,
                "libre": {"status": libre.STATE["status"], "detail": libre.STATE["detail"], "has_data": bool(latest)},
                "meals": todays_meals(t), "doses": doses, "last_dose": last, "drinks": drinks,
                "settings": {k: s.get(k) for k in ("water_goal", "glass_ml", "coffee_mg", "chai_mg")}}

    # ---------- meals ----------

    def save_photo(raw, meal_id):
        name = f"meal-{meal_id}.jpg"
        taken = None
        try:
            img = Image.open(io.BytesIO(raw))
            exif = img.getexif()
            dt = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, DateTime
            if dt:
                taken = datetime.strptime(str(dt).strip()[:19], "%Y:%m:%d %H:%M:%S")
            img = ImageOps.exif_transpose(img).convert("RGB")
            big = img.copy()
            big.thumbnail((1600, 1600))
            big.save(photos / name, "JPEG", quality=88)
            img.thumbnail((360, 360))
            img.save(photos / f"thumb-{name}", "JPEG", quality=80)
        except Exception as error:
            log.warning("Couldn't read the photo: %s", error)
            (photos / name).write_bytes(raw)
            return name, None, False
        return name, taken, True

    @app.post("/api/meals")
    async def add_meal(photo: UploadFile = File(None), source: str = Form("pc"), slot: str = Form("")):
        t = now()
        mid = db.run("INSERT INTO meals (at, slot, status, source, created) VALUES (?, ?, 'dish', ?, ?)",
                     (iso(t), slot or slot_for(t), source, iso(t)))
        if photo is not None:
            raw = await photo.read()
            if len(raw) > 25 * 1024 * 1024:
                db.run("DELETE FROM meals WHERE id = ?", (mid,))
                raise HTTPException(413, "That photo is over 25 MB")
            name, taken, ok = save_photo(raw, mid)
            at = t
            if taken and t - timedelta(hours=20) <= taken <= t + timedelta(minutes=5):
                at = taken  # a photo snapped earlier keeps the time you took it
            db.run("UPDATE meals SET photo = ?, at = ?, slot = ? WHERE id = ?",
                   (name, iso(at), slot or slot_for(at), mid))
        return meal_out(db.one("SELECT * FROM meals WHERE id = ?", (mid,)), t)

    @app.post("/api/meals/{mid}")
    async def update_meal(mid: int, request: Request):
        body = await request.json()
        m = db.one("SELECT * FROM meals WHERE id = ?", (mid,))
        if not m:
            raise HTTPException(404)
        t = now()
        sets = {}
        if body.get("restore"):
            sets["deleted"] = 0
        if "slot" in body and body["slot"] in SLOTS:
            sets["slot"] = body["slot"]
        if "at" in body:
            try:
                at = parse(body["at"])
                if at <= t + timedelta(minutes=5):
                    sets["at"] = iso(at)
            except ValueError:
                pass
        if body.get("redo"):
            sets.update(status="dish", dish=None, carbs=None, protein=None, portion=1)
        if body.get("dish"):
            name = " ".join(str(body["dish"]).split())[:60]
            known = find(db, name)
            if not known:
                if body.get("carbs") is None:
                    raise HTTPException(400, "New dish: give its carbs and protein")
                c, p = float(body["carbs"]), float(body.get("protein") or 0)
                db.run("INSERT OR REPLACE INTO custom_dishes (name, slot, carbs, protein) VALUES (?, ?, ?, ?)",
                       (name, m["slot"], c, p))
                known = {"name": name, "carbs": c, "protein": p}
            sets.update(dish=known["name"], carbs=known["carbs"], protein=known["protein"], portion=1)
            if m["status"] == "dish":
                sets["status"] = "dose"
        if "portion" in body and (m["dish"] or sets.get("dish")):
            base = find(db, sets.get("dish") or m["dish"])
            k = max(0.25, min(4, float(body["portion"])))
            if base:
                sets.update(portion=k, carbs=round(base["carbs"] * k), protein=round(base["protein"] * k))
        if "carbs" in body and not body.get("dish") and m["dish"]:
            c = max(0, round(float(body["carbs"])))
            sets["carbs"] = c
            # remember your own serving of this dish for next time
            k = m["portion"] or 1
            base = find(db, m["dish"])
            db.run("INSERT OR REPLACE INTO custom_dishes (name, slot, carbs, protein) VALUES (?, ?, ?, ?)",
                   (m["dish"], (base or {}).get("slot", m["slot"]), round(c / k), (base or {}).get("protein", m["protein"] or 0)))
        if "dose" in body:
            u = max(0, min(100, float(body["dose"])))
            sets.update(dose_units=u, status="watch")
            at = sets.get("at") or m["at"]
            ex = db.one("SELECT id FROM doses WHERE meal_id = ? AND deleted = 0", (mid,))
            if ex:
                db.run("UPDATE doses SET units = ? WHERE id = ?", (u, ex["id"]))
            else:
                db.run("INSERT INTO doses (at, insulin, units, meal_id, source) VALUES (?, 'Humalog', ?, ?, ?)",
                       (at, u, mid, m["slot"]))
        if body.get("no_dose"):
            sets.update(dose_units=None, status="watch")
            db.run("UPDATE doses SET deleted = 1 WHERE meal_id = ?", (mid,))
        if sets:
            cols = ", ".join(f"{k} = ?" for k in sets)
            db.run(f"UPDATE meals SET {cols} WHERE id = ?", (*sets.values(), mid))
        m = db.one("SELECT * FROM meals WHERE id = ?", (mid,))
        return meal_out(with_response(db, [m], t)[0], t)

    @app.delete("/api/meals/{mid}")
    def delete_meal(mid: int):
        db.run("UPDATE meals SET deleted = 1 WHERE id = ?", (mid,))
        db.run("UPDATE doses SET deleted = 1 WHERE meal_id = ?", (mid,))
        return {"ok": True}

    @app.post("/api/meals/{mid}/restore")
    def restore_meal(mid: int):
        db.run("UPDATE meals SET deleted = 0 WHERE id = ?", (mid,))
        m = db.one("SELECT dose_units FROM meals WHERE id = ?", (mid,))
        if m and m["dose_units"] is not None:
            db.run("UPDATE doses SET deleted = 0 WHERE meal_id = ?", (mid,))
        return {"ok": True}

    @app.get("/api/dishes")
    def dishes():
        counts = {r["dish"]: r["n"] for r in db.q("SELECT dish, COUNT(*) AS n FROM meals WHERE deleted = 0 AND dish IS NOT NULL GROUP BY dish")}
        out = [{**d, "n": counts.get(d["name"], 0)} for d in all_dishes(db).values()]
        out.sort(key=lambda d: (-d["n"], d["name"]))
        return out

    # ---------- insulin and drinks ----------

    @app.post("/api/doses")
    async def add_dose(request: Request):
        b = await request.json()
        if b.get("insulin") not in ("Humalog", "Tresiba"):
            raise HTTPException(400)
        at = now() - timedelta(minutes=int(b.get("ago") or 0))
        u = max(0.5, min(100, float(b["units"])))
        did = db.run("INSERT INTO doses (at, insulin, units, source) VALUES (?, ?, ?, 'Logged by hand')", (iso(at), b["insulin"], u))
        return {"id": did, "at": iso(at)}

    @app.delete("/api/doses/{did}")
    def del_dose(did: int):
        db.run("UPDATE doses SET deleted = 1 WHERE id = ?", (did,))
        return {"ok": True}

    @app.post("/api/doses/{did}/restore")
    def restore_dose(did: int):
        db.run("UPDATE doses SET deleted = 0 WHERE id = ?", (did,))
        return {"ok": True}

    @app.post("/api/drinks")
    async def add_drink(request: Request):
        b = await request.json()
        kind = b.get("kind")
        if kind not in ("coffee", "water"):
            raise HTTPException(400)
        s = db.settings()
        typ = b.get("type") if kind == "coffee" else None
        mg = 0
        if kind == "coffee":
            mg = float(s["chai_mg"] if typ == "Chai" else s["coffee_mg"])
        did = db.run("INSERT INTO drinks (at, kind, type, mg) VALUES (?, ?, ?, ?)", (iso(now()), kind, typ, mg))
        return {"id": did}

    @app.delete("/api/drinks/{did}")
    def del_drink(did: int):
        db.run("UPDATE drinks SET deleted = 1 WHERE id = ?", (did,))
        return {"ok": True}

    # ---------- insights, ask, settings ----------

    @app.get("/api/insights")
    def get_insights(period: str = "day"):
        if period not in ("day", "week", "month"):
            period = "day"
        return insights(db, period, now())

    @app.post("/api/ask")
    async def ask(request: Request):
        b = await request.json()
        q = str(b.get("q", ""))[:500]
        out = ask_mod.answer(db, q, now())
        out["chips"] = [c for c in ask_mod.CHIPS if c != q][:3]
        return out

    @app.get("/api/ask/chips")
    def chips():
        return ask_mod.CHIPS

    @app.get("/api/connect")
    def connect_info(request: Request):
        import segno

        host = local_ip()
        port = request.url.port or PORT
        url = f"http://{host}:{port}/phone?k={key}"
        qr = segno.make(url, error="m")
        buf = io.BytesIO()
        qr.save(buf, kind="svg", scale=5, dark="#3D4B63", light="#FFFFFF", border=2, xmldecl=False, svgns=True)
        return {"url": url, "qr": buf.getvalue().decode(), "libre": libre.STATE,
                "env": str(Path(os.environ.get("PP_ENV_FILE", "")).resolve()) if os.environ.get("PP_ENV_FILE") else ""}

    @app.post("/api/settings")
    async def save_settings(request: Request):
        b = await request.json()
        for k in ("water_goal", "glass_ml", "coffee_mg", "chai_mg"):
            if k in b:
                v = max(0, min(5000, int(float(b[k]))))
                db.set_setting(k, v)
        return db.settings()

    @app.get("/api/export.csv")
    def export():
        rows = db.q("SELECT m.at, m.slot, m.dish, m.carbs, m.protein, m.dose_units FROM meals m WHERE deleted = 0 ORDER BY at")
        t = now()
        lines = ["time,meal,dish,carbs_g,protein_g,humalog_u,rise_mg_dl,peak_min"]
        for r in rows:
            resp = meal_response(db, parse(r["at"]), t)
            rise = resp["rise"] if resp and resp["complete"] else ""
            peak = resp["peak_min"] if resp and resp["complete"] else ""
            dish = (r["dish"] or "").replace('"', "'")
            lines.append(f'{r["at"]},{r["slot"]},"{dish}",{r["carbs"] or ""},{r["protein"] or ""},'
                         f'{"" if r["dose_units"] is None else r["dose_units"]},{rise},{peak}')
        return Response("\n".join(lines) + "\n", media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=plate-pulse-meals.csv"})

    return app
