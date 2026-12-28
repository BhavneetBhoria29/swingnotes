"""Compare local models on the same swings. Run: python evaluate.py --lang en"""
import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

import httpx

from swingnotes.coach import MODELS, ask_model, coach

parser = argparse.ArgumentParser()
parser.add_argument("--lang", choices=["en", "de"], default="en")
parser.add_argument("--models", nargs="+", default=list(MODELS))
parser.add_argument("--data", default="data/swings.json")
parser.add_argument("--out", help="where to save, default data/results_LANG.json")
args = parser.parse_args()

rows = json.loads(Path(args.data).read_text())
report = {}
with httpx.Client(timeout=300) as client:
    for model in args.models:
        # Warm up so model loading time doesn't distort the first result.
        ask_model(client, model, [{"role": "user", "content": "Say ok."}],
                  {"type": "object", "properties": {"ok": {"type": "boolean"}}})
        results = [{"id": r["id"], **coach(r["swing"], model, args.lang, client)} for r in rows]
        called = [r for r in results if r["source"] != "none"]
        passed = sum(r["source"] == "model" for r in called)
        report[model] = {
            "model_calls": len(called),
            "passed_guard": passed,
            "pass_rate": round(passed / len(called), 3),
            "problems": dict(Counter(p for r in called for p in set(r["problems"]))),
            "median_seconds": round(statistics.median(r["seconds"] for r in called), 2),
            "slowest_seconds": max(r["seconds"] for r in called),
            "results": results,
        }
        print(model, {k: v for k, v in report[model].items() if k != "results"})

out = Path(args.out or f"data/results_{args.lang}.json")
out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print("Saved", out)
