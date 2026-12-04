"""Starter list of Indian dishes with carbs and protein for one typical home serving.

These are rough estimates to save typing, not lab values. Portions vary a lot, so the
app lets you pick half, one and a half or double, nudge the carbs, and add your own
dishes. Your own dishes and edits are kept in the database and win over this list.

Each entry: name, usual meal, carbs in grams, protein in grams, what one serving means.
"""

DISHES = [
    # Breakfast
    ("Idli with sambar", "Breakfast", 50, 11, "3 idli, 1 cup sambar"),
    ("Plain dosa with chutney", "Breakfast", 40, 6, "1 dosa"),
    ("Masala dosa with sambar", "Breakfast", 68, 12, "1 dosa, 1 cup sambar"),
    ("Rava dosa", "Breakfast", 45, 6, "1 dosa"),
    ("Uttapam", "Breakfast", 45, 8, "2 small"),
    ("Pesarattu", "Breakfast", 30, 12, "2"),
    ("Medu vada with sambar", "Breakfast", 40, 10, "2 vada"),
    ("Pongal", "Breakfast", 45, 9, "1 cup"),
    ("Upma", "Breakfast", 42, 7, "1 cup"),
    ("Poha", "Breakfast", 50, 6, "1 cup"),
    ("Sabudana khichdi", "Breakfast", 65, 3, "1 cup"),
    ("Aloo paratha with curd", "Breakfast", 70, 14, "2 parathas"),
    ("Plain paratha", "Breakfast", 50, 8, "2 parathas"),
    ("Methi thepla", "Breakfast", 36, 7, "2"),
    ("Moong dal chilla", "Breakfast", 28, 14, "2"),
    ("Besan chilla", "Breakfast", 26, 12, "2"),
    ("Dhokla", "Breakfast", 28, 8, "4 pieces"),
    ("Puri bhaji", "Breakfast", 60, 9, "3 puris"),
    ("Egg bhurji with roti", "Breakfast", 32, 18, "2 eggs, 2 rotis"),
    ("Omelette with toast", "Breakfast", 28, 16, "2 eggs, 2 slices"),
    ("Boiled eggs", "Breakfast", 1, 12, "2 eggs"),
    ("Oats porridge", "Breakfast", 30, 8, "1 cup"),
    ("Bread butter toast", "Breakfast", 26, 5, "2 slices"),
    # Lunch and dinner
    ("Dal rice", "Lunch", 70, 14, "1 cup rice, 1 cup dal"),
    ("Rajma chawal", "Lunch", 78, 19, "1 cup rice, 1 cup rajma"),
    ("Chole chawal", "Lunch", 80, 17, "1 cup rice, 1 cup chole"),
    ("Kadhi chawal", "Lunch", 72, 10, "1 cup rice, 1 cup kadhi"),
    ("Sambar rice", "Lunch", 68, 10, "1.5 cups"),
    ("Curd rice", "Lunch", 45, 9, "1.5 cups"),
    ("Lemon rice", "Lunch", 55, 5, "1.5 cups"),
    ("Bisi bele bath", "Lunch", 60, 10, "1.5 cups"),
    ("Khichdi", "Dinner", 55, 12, "1.5 cups"),
    ("Veg pulao", "Lunch", 58, 7, "1.5 cups"),
    ("Veg biryani", "Lunch", 70, 9, "1.5 cups"),
    ("Chicken biryani", "Dinner", 72, 26, "1.5 cups"),
    ("Mutton biryani", "Dinner", 70, 24, "1.5 cups"),
    ("Brown rice with dal", "Lunch", 65, 15, "1 cup rice, 1 cup dal"),
    ("Roti sabzi", "Lunch", 45, 9, "2 rotis, 1 cup sabzi"),
    ("Roti dal", "Dinner", 50, 14, "2 rotis, 1 cup dal"),
    ("Millet roti with sabzi", "Dinner", 45, 8, "2 rotis"),
    ("Thali", "Lunch", 95, 18, "rice, dal, sabzi, 2 rotis"),
    ("Paneer curry with roti", "Dinner", 45, 20, "2 rotis"),
    ("Palak paneer with roti", "Dinner", 42, 20, "2 rotis"),
    ("Chicken curry with roti", "Dinner", 40, 28, "2 rotis"),
    ("Chicken curry with rice", "Dinner", 62, 28, "1 cup rice"),
    ("Fish curry with rice", "Lunch", 60, 25, "1 cup rice"),
    ("Egg curry with rice", "Dinner", 60, 16, "1 cup rice, 2 eggs"),
    ("Dal makhani with naan", "Dinner", 75, 18, "1 naan"),
    ("Butter chicken with naan", "Dinner", 60, 32, "1 naan"),
    ("Chole bhature", "Lunch", 85, 16, "2 bhature"),
    ("Pav bhaji", "Dinner", 70, 10, "2 pav"),
    ("Paneer tikka", "Dinner", 8, 22, "6 pieces"),
    ("Tandoori chicken", "Dinner", 4, 35, "2 pieces"),
    ("Dal with salad", "Dinner", 25, 10, "1 cup dal, salad"),
    ("Masala dosa", "Dinner", 60, 9, "1 dosa"),
    # Snacks and sweets
    ("Samosa", "Snack", 50, 6, "2 samosas"),
    ("Pakora", "Snack", 30, 6, "6 pieces"),
    ("Vada pav", "Snack", 45, 6, "1"),
    ("Pani puri", "Snack", 38, 5, "6 puris"),
    ("Bhel puri", "Snack", 40, 6, "1 plate"),
    ("Chai and biscuits", "Snack", 20, 2, "1 cup, 2 biscuits"),
    ("Sprouts chaat", "Snack", 22, 10, "1 cup"),
    ("Roasted chana", "Snack", 25, 10, "half a cup"),
    ("Nuts", "Snack", 5, 6, "a handful"),
    ("Fruit", "Snack", 25, 1, "1 apple or similar"),
    ("Banana", "Snack", 27, 1, "1 medium"),
    ("Mango", "Snack", 25, 1, "1 cup"),
    ("Veg sandwich", "Snack", 32, 7, "2 slices"),
    ("Maggi noodles", "Snack", 52, 7, "1 packet"),
    ("Sweet lassi", "Snack", 40, 8, "1 glass"),
    ("Buttermilk", "Snack", 6, 4, "1 glass"),
    ("Mango shake", "Snack", 45, 7, "1 glass"),
    ("Fresh juice", "Snack", 26, 1, "1 glass"),
    ("Gulab jamun", "Snack", 45, 3, "2"),
    ("Jalebi", "Snack", 60, 1, "3 pieces"),
    ("Rasgulla", "Snack", 40, 4, "2"),
    ("Kheer", "Snack", 40, 7, "1 cup"),
    ("Gajar halwa", "Snack", 35, 4, "half a cup"),
    ("Laddoo", "Snack", 22, 3, "1"),
]

SLOTS = ["Breakfast", "Lunch", "Dinner", "Snack"]


def slot_for(dt):
    h = dt.hour + dt.minute / 60
    if 5 <= h < 11:
        return "Breakfast"
    if 11 <= h < 16:
        return "Lunch"
    if 19 <= h < 23.5:
        return "Dinner"
    return "Snack"


def all_dishes(db):
    """Starter list plus your own dishes. Your own entry wins when names match."""
    out = {name.lower(): {"name": name, "slot": slot, "carbs": c, "protein": p, "serving": s, "own": False}
           for name, slot, c, p, s in DISHES}
    for r in db.q("SELECT name, slot, carbs, protein FROM custom_dishes"):
        out[r["name"].lower()] = {"name": r["name"], "slot": r["slot"] or "Snack", "carbs": r["carbs"],
                                  "protein": r["protein"], "serving": "your portion", "own": True}
    return out


def find(db, name):
    return all_dishes(db).get((name or "").strip().lower())
