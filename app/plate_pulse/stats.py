"""Numbers worked out from your own log: meal rises, time in range, the coach and Insights.

The coach only describes patterns in your meals, drinks and readings. It never suggests
an insulin dose, ratio or timing. Patterns that touch insulin go to "For your doctor".
"""
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from .db import iso, parse

WATCH_MIN = 180          # how long a meal is watched
LOW, HIGH = 70, 180
BACK_UNDER = 140


# ---------- basics ----------

def fmt_time(dt):
    h = dt.hour % 12 or 12
    return f"{h}:{dt.minute:02d} {'PM' if dt.hour >= 12 else 'AM'}" if dt.minute else f"{h} {'PM' if dt.hour >= 12 else 'AM'}"


def fmt_dur(minutes):
    minutes = int(round(minutes))
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h} h {m} min"
    return f"{h} h" if h else f"{m} min"


def tir(vals):
    """Percent below 70, in 70 to 180, above 180."""
    if not vals:
        return None
    n = len(vals)
    lo = sum(v < LOW for v in vals) * 100 / n
    hi = sum(v > HIGH for v in vals) * 100 / n
    return [round(lo), round(100 - lo - hi), round(hi)]


def low_episodes(points):
    """Groups readings under 70 into episodes; a gap of 30 minutes starts a new one."""
    eps, cur = [], None
    for ts, v in points:
        if v < LOW:
            if cur and (ts - cur["end"]).total_seconds() <= 1800:
                cur["end"] = ts
                cur["min"] = min(cur["min"], v)
            else:
                cur = {"start": ts, "end": ts, "min": v}
                eps.append(cur)
        elif cur and (ts - cur["end"]).total_seconds() > 1800:
            cur = None
    return eps


def meal_response(db, at, now):
    """Rise after a meal: peak in the 3 hours after minus the reading closest to the meal."""
    pts = db.readings(at - timedelta(minutes=30), min(now, at + timedelta(minutes=WATCH_MIN)))
    before = [p for p in pts if p[0] <= at + timedelta(minutes=10)]
    after = [p for p in pts if p[0] > at]
    if not before or len(after) < 3:
        return None
    base_t, base = min(before, key=lambda p: abs((p[0] - at).total_seconds()))
    peak_t, peak = max(after, key=lambda p: p[1])
    out = {"base": round(base), "peak": round(peak), "rise": round(peak - base),
           "peak_min": round((peak_t - at).total_seconds() / 60),
           "complete": now >= at + timedelta(minutes=WATCH_MIN), "back_min": None,
           "curve": [[round((t - at).total_seconds() / 60), round(v)] for t, v in pts if t >= at - timedelta(minutes=5)]}
    if peak >= BACK_UNDER:
        for t, v in after:
            if t > peak_t and v < BACK_UNDER:
                out["back_min"] = round((t - at).total_seconds() / 60)
                break
    return out


# ---------- meals ----------

def meal_rows(db, start, end):
    return db.q("SELECT * FROM meals WHERE deleted = 0 AND at >= ? AND at <= ? ORDER BY at",
                (iso(start), iso(end)))


def with_response(db, meals, now):
    for m in meals:
        at = parse(m["at"])
        m["response"] = meal_response(db, at, now) if m["status"] in ("watch",) else None
        if m["status"] == "watch" and now >= at + timedelta(minutes=WATCH_MIN):
            m["status"] = "done"
    return meals


def slot4(slot):
    return slot if slot in ("Breakfast", "Lunch", "Dinner") else "Snacks"


# ---------- periods ----------

def period_range(period, now):
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        return today, now
    if period == "week":
        return today - timedelta(days=6), now
    return today.replace(day=1), now


def buckets(period, now):
    """(label, start, end) for each bar on the Insights charts."""
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        out = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            out.append(("Today" if i == 0 else d.strftime("%a"), d, d + timedelta(days=1)))
        return out
    if period == "month":
        first = today.replace(day=1)
        out, d = [], first
        while d <= today:
            e = min(d + timedelta(days=7), today + timedelta(days=1))
            label = f"{d.strftime('%b')} {d.day} to {(e - timedelta(days=1)).day}" if d == first else f"{d.day} to {(e - timedelta(days=1)).day}"
            out.append((label, d, e))
            d = e
        return out
    return []


def period_note(period, now):
    if period == "day":
        return now.strftime("%A, %B ") + str(now.day)
    if period == "week":
        s = now - timedelta(days=6)
        return s.strftime("%A, %B ") + str(s.day) + " to today"
    return now.strftime("%B") + " so far"


# ---------- dish stats ----------

def dish_stats(db, start, end, now):
    """Per dish: times eaten, average rise, slot counts."""
    meals = with_response(db, [m for m in meal_rows(db, start, end) if m["dish"]], now)
    by = defaultdict(lambda: {"n": 0, "rises": [], "slots": defaultdict(int), "carbs": []})
    for m in meals:
        d = by[m["dish"]]
        d["n"] += 1
        d["slots"][slot4(m["slot"])] += 1
        if m["carbs"] is not None:
            d["carbs"].append(m["carbs"])
        r = m.get("response")
        if r and r["complete"]:
            d["rises"].append(r["rise"])
    out = []
    for name, d in by.items():
        out.append({"dish": name, "n": d["n"], "rise": round(statistics.mean(d["rises"])) if d["rises"] else None,
                    "rises": len(d["rises"]), "slots": dict(d["slots"]),
                    "carbs": round(statistics.mean(d["carbs"])) if d["carbs"] else None})
    return out, meals


# ---------- insights ----------

def _tiles_glucose(vals):
    t = tir(vals)
    if not t:
        return None
    return t, round(statistics.mean(vals))


def coach(db, period, now):
    start, end = period_range(period, now)
    pts = db.readings(start, end)
    vals = [v for _, v in pts]
    dishes, meals = dish_stats(db, start, end, now)
    min_n = 1 if period == "day" else 2
    tiles, keep, tryc, doc = [], [], [], []

    t = tir(vals)
    if t:
        mean = statistics.mean(vals)
        tiles.append(["Time in range", f"{t[1]}%", "70 to 180 mg/dL", t])
        tiles.append(["Average", str(round(mean)), "mg/dL"])
    else:
        tiles.append(["Time in range", "--", "no Libre readings yet"])
        tiles.append(["Average", "--", "mg/dL"])
    eps = low_episodes(pts)
    if period == "month" and len(vals) >= 3:
        mean = statistics.mean(vals)
        cv = statistics.pstdev(vals) / mean * 100
        tiles.append(["GMI", f"{3.31 + 0.02392 * mean:.1f}%", "estimated A1c from your average"])
        tiles.append(["Variability", f"{round(cv)}%", "CV, steady is under 36%", "" if cv < 36 else "down"])
    else:
        tiles.append(["Lows", str(len(eps)), "under 70", "down" if eps else ""])
        if period == "day":
            done = [m for m in meals if m.get("response") and m["response"]["complete"]]
            big = max(done, key=lambda m: m["response"]["rise"], default=None)
            tiles.append(["Biggest rise", f"+{big['response']['rise']}" if big else "--",
                          f"{big['dish']} at {big['slot'].lower()}" if big else "no finished meals yet",
                          "down" if big and big["response"]["rise"] >= 60 else ""])
        else:
            days = (now.date() - start.date()).days + 1
            tiles.append(["Meals logged", str(len(meals)), f"over {days} day{'s' if days > 1 else ''}"])

    rated = [d for d in dishes if d["rise"] is not None and d["rises"] >= min_n]
    steady = sorted([d for d in rated if d["rise"] < 40], key=lambda d: d["rise"])[:3]
    risers = sorted([d for d in rated if d["rise"] >= 60], key=lambda d: -d["rise"])[:2]
    for d in steady:
        keep.append(f"{d['dish']} stayed steady, with an average rise of +{d['rise']}"
                    + (f" over {d['rises']} meals." if d['rises'] > 1 else "."))
    for d in risers:
        tryc.append(f"{d['dish']} rose +{d['rise']}" + (f" on average over {d['rises']} meals" if d['rises'] > 1 else "")
                    + ". Next time, test a smaller portion, adding dal, curd or salad, or a 15 minute walk after.")

    # Tresiba time of day
    tres = db.q("SELECT at FROM doses WHERE deleted = 0 AND insulin = 'Tresiba' AND at >= ? AND at <= ? ORDER BY at",
                (iso(start - timedelta(days=1 if period == 'day' else 0)), iso(end)))
    if period != "day" and len(tres) >= 4:
        mins = [parse(r["at"]).hour * 60 + parse(r["at"]).minute for r in tres]
        if max(mins) - min(mins) <= 60:
            keep.append(f"Tresiba logged on {len(tres)} days, all within the same hour.")
        elif max(mins) - min(mins) >= 120:
            lo, hi = min(mins), max(mins)
            doc.append(f"Your Tresiba time moved between {fmt_time(datetime(2000, 1, 1, lo // 60, lo % 60))} and "
                       f"{fmt_time(datetime(2000, 1, 1, hi // 60, hi % 60))}. Ask your doctor whether a fixed time matters for you.")

    # night lows and lows after a Humalog dose
    night = [e for e in eps if e["start"].hour < 6]
    if len(night) >= (1 if period == "day" else 2):
        doc.append(f"{len(night)} low{'s' if len(night) > 1 else ''} between midnight and 6 AM. Worth raising at your next visit.")
    hum = [parse(r["at"]) for r in db.q("SELECT at FROM doses WHERE deleted = 0 AND insulin = 'Humalog' AND at >= ? AND at <= ?",
                                         (iso(start - timedelta(hours=5)), iso(end)))]
    after_dose = [e for e in eps if any(timedelta(hours=2) <= e["start"] - h <= timedelta(hours=5) for h in hum)]
    if len(after_dose) >= 2:
        doc.append(f"{len(after_dose)} lows came 2 to 5 hours after a Humalog dose. Worth showing your doctor.")

    # late dinners still high at midnight
    if period != "day":
        late = [m for m in meals if parse(m["at"]).hour >= 21]
        still = 0
        for m in late:
            mid = parse(m["at"]).replace(hour=0, minute=0, second=0) + timedelta(days=1)
            near = db.readings(mid - timedelta(minutes=20), mid + timedelta(minutes=20))
            if near and near[0][1] > HIGH:
                still += 1
        if still >= 2:
            tryc.append(f"Dinners after 9 PM were still above 180 at midnight {still} times. Try finishing dinner earlier.")

    # water
    goal = int(db.setting("water_goal", "8"))
    if period != "day":
        bs = buckets("week", now) if period == "week" else [(None, start + timedelta(days=i), start + timedelta(days=i + 1))
                                                           for i in range((now.date() - start.date()).days + 1)]
        hit = 0
        for _, s, e in bs:
            n = db.one("SELECT COUNT(*) AS n FROM drinks WHERE deleted = 0 AND kind = 'water' AND at >= ? AND at < ?",
                       (iso(s), iso(e)))["n"]
            hit += n >= goal
        if hit and hit * 2 >= len(bs):
            keep.append(f"You hit your water goal on {hit} of {len(bs)} days.")
    if meals:
        keep.append(f"{len(meals)} meal{'s' if len(meals) > 1 else ''} logged.")

    if not tryc and not keep:
        keep.append("Log a few meals and this fills in with what's working for you.")
    nxt = {"day": "Updates as you log", "week": "Covers the last 7 days", "month": "Covers this month so far"}[period]
    return {"next": nxt, "tiles": tiles, "keep": keep[:3], "try": tryc[:3], "doc": " ".join(doc[:2])}


def nutrition(db, period, now):
    start, end = period_range(period, now)
    if period == "day":
        ms = [m for m in meal_rows(db, start, end) if m["carbs"] is not None]
        c = sum(m["carbs"] for m in ms)
        p = sum(m["protein"] or 0 for m in ms)
        top = max(ms, key=lambda m: m["carbs"], default=None)
        return {"tiles": [["Carbs", f"{round(c)} g", f"{len(ms)} meal{'s' if len(ms) != 1 else ''} today"],
                          ["Protein", f"{round(p)} g", "today"],
                          ["Most carbs", f"{round(top['carbs'])} g" if top else "-", top["dish"] if top else ""]],
                "labels": [m["slot"] for m in ms], "carbs": [round(m["carbs"]) for m in ms],
                "protein": [round(m["protein"] or 0) for m in ms], "per_day": False}
    labels, carbs, prot = [], [], []
    for label, s, e in buckets(period, now):
        ms = db.one("SELECT COALESCE(SUM(carbs),0) AS c, COALESCE(SUM(protein),0) AS p FROM meals "
                    "WHERE deleted = 0 AND at >= ? AND at < ?", (iso(s), iso(e)))
        days = max(1, min((e - s).days, (now - s).days + 1)) if period == "month" else 1
        labels.append(label)
        carbs.append(round(ms["c"] / days))
        prot.append(round(ms["p"] / days))
    total_days = len(carbs) if period == "week" else (now.date() - start.date()).days + 1
    tc = sum(c * (1 if period == "week" else 1) for c in carbs)
    if period == "week":
        tc, tp = sum(carbs), sum(prot)
        hi = max(range(len(carbs)), key=lambda i: carbs[i]) if any(carbs) else None
        tiles = [["Carbs", f"{tc:,} g", f"{round(tc / 7)} g a day"],
                 ["Protein", f"{tp:,} g", f"{round(tp / 7)} g a day"],
                 ["Highest carb day", labels[hi] if hi is not None else "-", f"{carbs[hi]} g" if hi is not None else ""]]
    else:
        row = db.one("SELECT COALESCE(SUM(carbs),0) AS c, COALESCE(SUM(protein),0) AS p FROM meals "
                     "WHERE deleted = 0 AND at >= ? AND at <= ?", (iso(start), iso(end)))
        tc, tp = round(row["c"]), round(row["p"])
        ratio = f"{tc / tp:.1f} to 1" if tp else "-"
        tiles = [["Carbs", f"{tc:,} g", f"{round(tc / total_days)} g a day"],
                 ["Protein", f"{tp:,} g", f"{round(tp / total_days)} g a day"],
                 ["Carbs to protein", ratio, "this month"]]
    return {"tiles": tiles, "labels": labels, "carbs": carbs, "protein": prot, "per_day": period == "month"}


def foods(db, period, now):
    start, end = period_range(period, now)
    cols = {"Breakfast": [], "Lunch": [], "Dinner": [], "Snacks": []}
    if period == "day":
        ms = with_response(db, [m for m in meal_rows(db, start, end) if m["dish"]], now)
        for m in ms:
            r = m.get("response")
            cols[slot4(m["slot"])].append({"dish": m["dish"], "carbs": round(m["carbs"]) if m["carbs"] is not None else None,
                                           "time": fmt_time(parse(m["at"])),
                                           "rise": r["rise"] if r and r["complete"] else None,
                                           "watching": m["status"] == "watch"})
        return {"mode": "day", "cols": cols, "note": "Carbs per meal and how far your glucose rose after"}
    dishes, _ = dish_stats(db, start, end, now)
    for d in dishes:
        for slot, n in d["slots"].items():
            cols[slot].append({"dish": d["dish"], "n": n, "rise": d["rise"]})
    for k in cols:
        cols[k].sort(key=lambda x: -x["n"])
        cols[k] = cols[k][:6]
    return {"mode": "range", "cols": cols, "note": f"How often you ate each dish this {period}, and your average rise after it"}


def drinks_stats(db, period, now):
    start, end = period_range(period, now)
    goal = int(db.setting("water_goal", "8"))
    ml = int(db.setting("glass_ml", "250"))
    if period == "day":
        rows = db.q("SELECT * FROM drinks WHERE deleted = 0 AND at >= ? AND at <= ? ORDER BY at", (iso(start), iso(end)))
        c = [r for r in rows if r["kind"] == "coffee"]
        w = [r for r in rows if r["kind"] == "water"]
        last = c[-1] if c else None
        return {"tiles": [["Coffee and chai", f"{len(c)} cup{'s' if len(c) != 1 else ''}", f"about {round(sum(r['mg'] or 0 for r in c))} mg caffeine"],
                          ["Last one", fmt_time(parse(last["at"])) if last else "-", last["type"] if last else "none today"],
                          ["Water", f"{len(w)} of {goal}", f"{len(w) * ml / 1000:g} L"]],
                "timeline": {"coffee": [r["at"] for r in c], "water": [r["at"] for r in w]}, "goal": goal}
    labels, cups, water, mg, late_days, hit = [], [], [], [], 0, 0
    for label, s, e in buckets(period, now):
        rows = db.q("SELECT * FROM drinks WHERE deleted = 0 AND at >= ? AND at < ?", (iso(s), iso(e)))
        days = max(1, min((e - s).days, (now - s).days + 1)) if period == "month" else 1
        c = [r for r in rows if r["kind"] == "coffee"]
        w = [r for r in rows if r["kind"] == "water"]
        labels.append(label)
        cups.append(round(len(c) / days, 1))
        water.append(round(len(w) / days, 1))
        mg.append(round(sum(r["mg"] or 0 for r in c) / days))
    day_rows = db.q("SELECT substr(at,1,10) AS d, kind, MAX(substr(at,12,2)) AS lasth, COUNT(*) AS n FROM drinks "
                    "WHERE deleted = 0 AND at >= ? AND at <= ? GROUP BY d, kind", (iso(start), iso(end)))
    late_days = sum(1 for r in day_rows if r["kind"] == "coffee" and int(r["lasth"]) >= 16)
    hit = sum(1 for r in day_rows if r["kind"] == "water" and r["n"] >= goal)
    ndays = (now.date() - start.date()).days + 1
    total_cups = db.one("SELECT COUNT(*) AS n, COALESCE(SUM(mg),0) AS mg FROM drinks WHERE deleted = 0 AND kind='coffee' AND at >= ? AND at <= ?",
                        (iso(start), iso(end)))
    total_w = db.one("SELECT COUNT(*) AS n FROM drinks WHERE deleted = 0 AND kind='water' AND at >= ? AND at <= ?",
                     (iso(start), iso(end)))["n"]
    tiles = [["Coffee and chai", f"{total_cups['n']} cups" if period == "week" else f"{total_cups['n'] / ndays:.1f} a day",
              f"about {round(total_cups['mg'] / ndays)} mg caffeine a day"],
             ["After 4 PM", f"{late_days} day{'s' if late_days != 1 else ''}", "had coffee or chai late"],
             ["Water", f"{total_w / ndays:.1f} a day", f"goal of {goal} hit on {hit} of {ndays} days"]]
    return {"tiles": tiles, "labels": labels, "cups": cups, "water": water, "goal": goal, "per_day": period == "month"}


def insights(db, period, now):
    return {"period": period, "note": period_note(period, now), "coach": coach(db, period, now),
            "nutrition": nutrition(db, period, now), "foods": foods(db, period, now),
            "drinks": drinks_stats(db, period, now)}
