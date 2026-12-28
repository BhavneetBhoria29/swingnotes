"""Score saved model answers again with the current guard. No model calls.

Run: python rescore.py data/baseline_en.json
"""
import json
import sys
from collections import Counter

from pydantic import ValidationError

from swingnotes.coach import Note
from swingnotes.guard import check

report = json.load(open(sys.argv[1], encoding="utf-8"))
for model, r in report.items():
    called = [x for x in r["results"] if x["source"] != "none"]
    counts, changed, passed = Counter(), [], 0
    for x in called:
        try:
            problems = check(Note.model_validate_json(x["raw"]).model_dump(), x["issues"])
        except ValidationError:
            problems = ["invalid_json"]
        passed += not problems
        counts.update(set(problems))
        if bool(problems) != bool(x["problems"]):
            changed.append((x["id"], x["problems"] or "passed", problems or "passed"))
    print(f"\n{model}: {passed} of {len(called)} passed ({passed / len(called):.1%})", dict(counts))
    for id_, old, new in changed:
        print(f"  #{id_}: {old} -> {new}")
