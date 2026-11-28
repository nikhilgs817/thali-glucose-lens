"""Ask: answers questions from your own log with a fixed set of queries.

It recognises a handful of question types (swaps, steadiest meals, biggest risers, one
dish, coffee, water, carbs and protein, time in range). Each answer says what it was
worked out from. It never suggests insulin doses, ratios or timing.

A small local model can be put in front of this later; it would only pick one of these
question types and fill in the dish, so the answers stay grounded in your data.
"""
import html
import re
import statistics
from datetime import timedelta

from .db import iso, parse
from .dishes import all_dishes
from .stats import dish_stats, low_episodes, tir

DOSE_WORDS = ["dose", "dosage", "units", " unit", "insulin", "humalog", "tresiba", "bolus", "ratio",
              "correction", "inject", "how much should i take", "how many u"]
SWAP_WORDS = ["instead", "alternative", "alternate", "altranative", "swap", "replace", "substitute",
              "what can i eat", "what should i eat", "spike", "spiked", "increase", "raised", "shot up", "lower"]
BEST_WORDS = ["steadiest", "steady", "best", "lowest", "safest", "good for"]
WORST_WORDS = ["worst", "biggest", "highest", "most", "risers", "spikes me"]
SLOT_WORDS = {"breakfast": "Breakfast", "morning": "Breakfast", "lunch": "Lunch", "dinner": "Dinner",
              "night": "Dinner", "snack": "Snacks", "evening": "Snacks"}
FAMILIES = {
    "rice": ["rice", "chawal", "biryani", "pulao", "khichdi", "bath", "pongal"],
    "chawal": ["rice", "chawal", "biryani", "pulao"],
    "roti": ["roti", "paratha", "thepla", "naan", "chapati"],
    "chapati": ["roti", "paratha", "thepla", "chapati"],
    "dosa": ["dosa", "uttapam", "pesarattu"],
    "sweet": ["jamun", "jalebi", "rasgulla", "kheer", "halwa", "laddoo", "lassi"],
    "fried": ["samosa", "pakora", "puri", "bhature", "vada"],
}
STOP = {"what", "which", "with", "after", "that", "this", "does", "have", "about", "when", "from", "eat", "eats",
        "make", "sure", "happen", "keeps", "keep", "most", "much", "many", "week", "month", "today", "could",
        "should", "would", "there", "their", "your", "mine", "food", "foods", "meal", "meals", "glucose", "sugar"}

TIPS = ("<p>Worth testing, not in your log yet: a smaller portion with more dal, curd or salad, "
        "eating the sabzi and dal before the rice, millet or brown rice, or a 15 minute walk after.</p>")


def e(s):
    return html.escape(str(s))


def _period(q, now):
    if "today" in q:
        return now.replace(hour=0, minute=0, second=0), "today"
    if "week" in q:
        return now - timedelta(days=7), "the last 7 days"
    return now - timedelta(days=30), "the last 30 days"


def _dish_hits(q, names):
    """Dishes your question names, by full name, a word from the name, or a family like rice."""
    q = q.lower()
    hits = [n for n in names if n.lower() in q]
    if hits:
        return hits
    words = [w for w in re.findall(r"[a-z]+", q) if len(w) >= 3 and w not in STOP]
    keys = set()
    for w in words:
        keys.update(FAMILIES.get(w, [w]))
    return [n for n in names if any(k in n.lower().split() or k in n.lower() for k in keys if len(k) >= 3)]


def _slot(q):
    for w, s in SLOT_WORDS.items():
        if w in q:
            return s
    return None


def _src(text):
    return f'<p class="src">{e(text)}</p>'


def answer(db, question, now):
    q = " " + question.lower().strip() + " "
    start, label = _period(q, now)
    stats, meals = dish_stats(db, start, now, now)
    rated = [d for d in stats if d["rise"] is not None]
    names = sorted({d["dish"] for d in stats} | {v["name"] for v in all_dishes(db).values()}, key=len, reverse=True)
    hits = _dish_hits(q, names)
    mine = [d for d in rated if d["dish"] in hits]
    slot = _slot(q)

    if any(w in q for w in DOSE_WORDS):
        out = "<p>I can't suggest insulin doses or ratios. That's one for your diabetes care team.</p>"
        if mine:
            d = max(mine, key=lambda d: d["rise"])
            out += (f"<p>What I can show you: {e(d['dish'])} rose <b>+{d['rise']}</b> on average over "
                    f"{d['rises']} meal{'s' if d['rises'] > 1 else ''} in {label}. That's a good example to bring to your next visit.</p>")
        return {"html": out, "guard": True}

    if not meals:
        return {"html": "<p>I don't have any meals in your log yet. Snap a few and I'll answer from what you actually ate.</p>"}

    def ranked(pool, key):
        return sorted(pool, key=key)

    if hits and any(w in q for w in SWAP_WORDS):
        if not mine:
            names_txt = ", ".join(e(h) for h in hits[:3])
            return {"html": f"<p>I don't have a finished glucose reading after {names_txt} in {label} yet. "
                            f"Once a meal has been watched for 3 hours I can compare it.</p>" + TIPS}
        worst = max(mine, key=lambda d: d["rise"])
        slots = set(worst["slots"]) or {"Lunch"}
        pool = [d for d in rated if d["dish"] not in hits and set(d["slots"]) & slots and d["rise"] <= worst["rise"] - 15]
        pool = ranked(pool, lambda d: d["rise"])[:3]
        mine = sorted(mine, key=lambda d: -d["rise"])[:3]
        if len(mine) == 1:
            out = (f"<p>{e(worst['dish'])} rose <b>+{worst['rise']}</b> on average over {worst['rises']} "
                   f"meal{'s' if worst['rises'] > 1 else ''} in {label}.</p>")
        else:
            out = f"<p>In {label}, on average:</p><ul>" + "".join(
                f"<li><b>{e(d['dish'])}</b>: +{d['rise']} over {d['rises']} meal{'s' if d['rises'] > 1 else ''}</li>"
                for d in mine) + "</ul>"
        if pool:
            out += "<p>What ran lower in your own log at the same meals:</p><ul>" + "".join(
                f"<li><b>{e(d['dish'])}</b>: +{d['rise']}, eaten {d['n']} time{'s' if d['n'] > 1 else ''}</li>" for d in pool) + "</ul>"
        else:
            out += "<p>Nothing else at that meal has run clearly lower in your log yet.</p>"
        return {"html": out + TIPS + _src(f"From {sum(d['rises'] for d in rated)} watched meals in {label}")}

    if any(w in q for w in BEST_WORDS) or (any(w in q for w in WORST_WORDS) and not hits):
        pool = [d for d in rated if not slot or slot in d["slots"]]
        best = any(w in q for w in BEST_WORDS)
        pool = ranked(pool, lambda d: d["rise"] if best else -d["rise"])[:5]
        where = f"{slot.lower()}s" if slot else "meals"
        if not pool:
            return {"html": f"<p>I don't have watched {where} in {label} yet.</p>"}
        head = f"Your steadiest {where}" if best else f"Your biggest risers among {where}"
        out = f"<p>{head} in {label}:</p><ul>" + "".join(
            f"<li><b>{e(d['dish'])}</b>: +{d['rise']}</li>" for d in pool) + "</ul>"
        return {"html": out + _src(f"From {sum(d['rises'] for d in pool)} watched meals")}

    if any(w in q for w in ["chai", "coffee", "caffeine", " tea "]):
        rows = db.q("SELECT at, mg FROM drinks WHERE deleted = 0 AND kind = 'coffee' AND at >= ?", (iso(now - timedelta(days=14)),))
        if not rows:
            return {"html": "<p>You haven't logged any coffee or chai in the last 2 weeks. Tap + Coffee or + Chai when you have one.</p>"}
        late_days = {r["at"][:10] for r in rows if int(r["at"][11:13]) >= 16}
        out = f"<p>You logged {len(rows)} cups in the last 2 weeks, with coffee or chai after 4 PM on {len(late_days)} days.</p>"
        late, other = [], []
        for i in range(1, 15):
            d = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0)
            night = [v for _, v in db.readings(d + timedelta(days=1), d + timedelta(days=1, hours=6))]
            if night:
                (late if d.strftime("%Y-%m-%d") in late_days else other).append(statistics.mean(night))
        if len(late) >= 4 and len(other) >= 4:
            diff = round(statistics.mean(late) - statistics.mean(other))
            out += (f"<p>Nights after a late cup averaged {abs(diff)} mg/dL {'higher' if diff >= 0 else 'lower'} "
                    f"than other nights ({len(late)} against {len(other)} nights). Small differences like this can be chance.</p>")
        else:
            out += "<p>I need at least 4 nights with and without a late cup before I can compare your nights.</p>"
        return {"html": out}

    if "water" in q:
        goal = int(db.setting("water_goal", "8"))
        rows = db.q("SELECT substr(at,1,10) AS d, COUNT(*) AS n FROM drinks WHERE deleted = 0 AND kind = 'water' "
                    "AND at >= ? GROUP BY d", (iso(now - timedelta(days=7)),))
        total = sum(r["n"] for r in rows)
        hit = sum(r["n"] >= goal for r in rows)
        return {"html": f"<p>You averaged {total / 7:.1f} glasses a day over the last 7 days and hit your goal of {goal} on {hit} day{'s' if hit != 1 else ''}.</p>"}

    if any(w in q for w in ["carb", "protein"]):
        row = db.one("SELECT COALESCE(SUM(carbs),0) AS c, COALESCE(SUM(protein),0) AS p, COUNT(*) AS n FROM meals "
                     "WHERE deleted = 0 AND at >= ?", (iso(start),))
        days = max(1, (now - start).days)
        return {"html": f"<p>In {label} you logged about <b>{round(row['c'] / days)} g carbs</b> and "
                        f"<b>{round(row['p'] / days)} g protein</b> a day, over {row['n']} meals.</p>"
                        + _src("Carbs and protein are estimates from the dish list and your portions")}

    if any(w in q for w in ["range", "average", "a1c", "gmi", "lows", "low "]):
        pts = db.readings(start, now)
        if not pts:
            return {"html": "<p>I don't have Libre readings for that time yet.</p>"}
        vals = [v for _, v in pts]
        t = tir(vals)
        mean = statistics.mean(vals)
        return {"html": f"<p>In {label}: <b>{t[1]}%</b> in range, average {round(mean)} mg/dL, "
                        f"GMI about {3.31 + 0.02392 * mean:.1f}%, and {len(low_episodes(pts))} lows under 70.</p>"}

    if mine:
        out = "<ul>" + "".join(
            f"<li><b>{e(d['dish'])}</b>: eaten {d['n']} time{'s' if d['n'] > 1 else ''}, average rise +{d['rise']}"
            + (f", about {d['carbs']} g carbs" if d["carbs"] else "") + "</li>" for d in mine[:4]) + "</ul>"
        return {"html": f"<p>From {label}:</p>" + out}
    if hits:
        return {"html": f"<p>I don't have a finished reading after {e(hits[0])} in {label} yet.</p>"}

    return {"html": "<p>I can answer from your own log about:</p><ul><li>what to eat instead of a dish that spiked you</li>"
                    "<li>your steadiest or biggest-rising breakfasts, lunches, dinners and snacks</li>"
                    "<li>one dish, like dal rice or poha</li><li>coffee, chai and water</li>"
                    "<li>carbs and protein, time in range and your average</li></ul>"}


CHIPS = ["White rice spiked me. What can I eat instead?", "Which breakfast keeps me steadiest?",
         "What are my biggest risers this month?", "Does my evening chai matter?"]
