"""Quick check that readings are arriving: plots the last 24 hours from glucose.db.

A throwaway check for milestone 1. The real chart lives on the app's one page.
"""
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt

db_path = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent / "glucose.db")
rows = sqlite3.connect(db_path).execute("SELECT ts, mg_dl FROM readings ORDER BY ts").fetchall()
points = [(datetime.fromisoformat(ts), v) for ts, v in rows]
if points:
    newest = points[-1][0]
    points = [p for p in points if p[0] >= newest - timedelta(hours=24)]
if not points:
    sys.exit("No readings yet. Run glucose_service.py --once first.")

times, values = zip(*points)
fig, ax = plt.subplots(figsize=(10, 4))
ax.axhspan(70, 180, color="#16a34a", alpha=0.08, label="70 to 180 mg/dL")
ax.plot(times, values, color="#3D4B63", linewidth=1.8)
ax.set_ylabel("mg/dL")
ax.set_title(f"Last 24 hours, {len(values)} readings, latest {values[-1]:.0f} mg/dL")
ax.legend(loc="upper left", frameon=False)
fig.autofmt_xdate()
plt.tight_layout()
plt.show()
