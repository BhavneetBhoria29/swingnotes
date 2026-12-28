"""Create 30 SYNTHETIC swings: 6 clean, 24 with one or two planted issues.

Fresh swings for a final test: python make_data.py --seed 2027 --out data/swings_final.json
"""
import argparse
import json
import random
from pathlib import Path

from swingnotes.analysis import RANGES

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=int, default=7)
parser.add_argument("--out", default="data/swings.json")
args = parser.parse_args()

random.seed(args.seed)
rows = []
for n in range(30):
    swing = {m: round(random.uniform(r["low"], r["high"]), 1) for m, r in RANGES.items()}
    planted = {}
    if n >= 6:
        for m in random.sample(list(RANGES), 1 if n < 18 else 2):
            r = RANGES[m]
            gap = random.uniform(0.2, 0.8) * (r["high"] - r["low"])
            direction = random.choice(["too_low", "too_high"])
            swing[m] = round(r["low"] - gap if direction == "too_low" else r["high"] + gap, 1)
            planted[m] = direction
    rows.append({"id": n + 1, "swing": swing, "expected": planted})
Path(args.out).write_text(json.dumps(rows, indent=2))
print(f"Wrote {len(rows)} swings")
