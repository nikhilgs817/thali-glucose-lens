"""Made-up month of meals, insulin, drinks and Libre readings, for trying the app.

Only used with `python run.py --demo`, which keeps everything in a separate data-demo
folder, so it never mixes with your real log.
"""
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plate_pulse.db import DB, iso  # noqa: E402
from plate_pulse.dishes import DISHES  # noqa: E402

# dish: rough rise it causes in this made-up person
RISE = {"Idli with sambar": 46, "Poha": 53, "Upma": 42, "Moong dal chilla": 29, "Egg bhurji with roti": 20,
        "Dal rice": 64, "Rajma chawal": 72, "Roti sabzi": 38, "Curd rice": 43, "Chole bhature": 88,
        "Roti dal": 41, "Masala dosa": 52, "Chicken curry with rice": 62, "Chicken biryani": 79, "Veg pulao": 56,
        "Chai and biscuits": 25, "Fruit": 21, "Samosa": 64, "Jalebi": 92}
MENU = {"Breakfast": ["Idli with sambar", "Poha", "Upma", "Moong dal chilla", "Egg bhurji with roti"],
        "Lunch": ["Dal rice", "Rajma chawal", "Roti sabzi", "Curd rice", "Chole bhature"],
        "Dinner": ["Roti dal", "Masala dosa", "Chicken curry with rice", "Chicken biryani", "Veg pulao"],
        "Snack": ["Chai and biscuits", "Fruit", "Samosa", "Jalebi"]}
TIMES = {"Breakfast": (8, 20), "Lunch": (13, 0), "Dinner": (20, 15), "Snack": (17, 15)}


def bump(x, amp, peak=55):
    if x <= 0:
        return 0
    r = x / peak
    return amp * r * r * math.exp(2 * (1 - r))


def seed(data_dir, days=28, now=None):
    db = DB(Path(data_dir) / "plate-pulse.db")
    if db.one("SELECT COUNT(*) AS n FROM meals")["n"]:
        return db
    rnd = random.Random(7)
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    start = (now - timedelta(days=days)).replace(hour=0, minute=0)
    info = {n: (c, p) for n, _, c, p, _ in DISHES}
    meals = []
    d = start
    while d.date() <= now.date():
        for slot in ("Breakfast", "Lunch", "Snack", "Dinner"):
            if slot == "Snack" and rnd.random() < 0.4:
                continue
            h, m = TIMES[slot]
            at = d.replace(hour=h, minute=m) + timedelta(minutes=rnd.randint(-35, 35))
            if at > now - timedelta(minutes=20):
                continue
            dish = rnd.choice(MENU[slot])
            walk = slot == "Dinner" and rnd.random() < 0.4
            rise = RISE[dish] * (0.6 if walk else 1) * rnd.uniform(0.8, 1.2)
            meals.append((at, slot, dish, rise))
        d += timedelta(days=1)

    readings = []
    t = start
    while t <= now:
        v = 105 + 8 * math.sin(t.hour / 24 * 2 * math.pi) + rnd.uniform(-4, 4)
        for at, _, _, rise in meals:
            v += bump((t - at).total_seconds() / 60, rise)
        if t.hour in (3, 4) and t.day % 9 == 0:
            v -= 45
        readings.append((iso(t), iso(t), round(v, 1), 0, 0, None, "demo"))
        t += timedelta(minutes=15)
    db.many("INSERT OR IGNORE INTO readings VALUES (?,?,?,?,?,?,?)", readings)

    for at, slot, dish, _ in meals:
        c, p = info[dish]
        u = max(1, round(c / 12))
        status = "watch"
        mid = db.run("INSERT INTO meals (at, slot, dish, carbs, protein, status, dose_units, source, created) "
                     "VALUES (?,?,?,?,?,?,?,?,?)", (iso(at), slot, dish, c, p, status, u, "demo", iso(at)))
        db.run("INSERT INTO doses (at, insulin, units, meal_id, source) VALUES (?,?,?,?,?)", (iso(at), "Humalog", u, mid, slot))
    d = start
    while d.date() <= now.date():
        at = d.replace(hour=21) + timedelta(minutes=rnd.randint(-20, 40))
        if at < now:
            db.run("INSERT INTO doses (at, insulin, units, source) VALUES (?,?,?,?)", (iso(at), "Tresiba", 20, "Logged by hand"))
        for h in (7, 9, 11, 13, 15, 17, 19, 21)[: rnd.randint(4, 8)]:
            at = d.replace(hour=h, minute=rnd.randint(0, 59))
            if at < now:
                db.run("INSERT INTO drinks (at, kind, mg) VALUES (?, 'water', 0)", (iso(at),))
        for h, typ, mg in ((8, "Filter coffee", 80), (17, "Chai", 40)):
            at = d.replace(hour=h, minute=rnd.randint(0, 50))
            if at < now and rnd.random() < 0.85:
                db.run("INSERT INTO drinks (at, kind, type, mg) VALUES (?, 'coffee', ?, ?)", (iso(at), typ, mg))
        d += timedelta(days=1)
    # a fresh meal waiting for its dish, so the steps show
    db.run("INSERT INTO meals (at, slot, status, source, created) VALUES (?, ?, 'dish', 'demo', ?)",
           (iso(now - timedelta(minutes=3)), "Snack", iso(now)))
    return db


if __name__ == "__main__":
    seed(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data-demo")
