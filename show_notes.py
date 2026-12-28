"""Print every rejected note and the first 8 passed notes per model."""
import json
import sys

report = json.load(open(sys.argv[1]))
for model, r in report.items():
    for source, limit in (("template", None), ("model", 24)):
        rows = [x for x in r["results"] if x["source"] == source][:limit]
        print(f"\n=== {model} | {'REJECTED' if source == 'template' else 'PASSED'}")
        for x in rows:
            print(f"\n#{x['id']} {x['problems']}")
            for i in x["issues"]:
                print(f"  data:  {i['metric']} {i['value']} {i['direction']} ({i['low']} to {i['high']})")
            print("  model:", " ".join(x["raw"].split()))
