"""Step 1: plain Python finds the issues. The model never does maths."""
import json
from pathlib import Path

RANGES = json.loads(
    (Path(__file__).parent.parent / "data" / "ranges.json").read_text(encoding="utf-8")
)


def find_issues(swing: dict, top: int = 2) -> list[dict]:
    """Return the metrics furthest outside their range, worst first."""
    issues = []
    for metric, r in RANGES.items():
        value = swing[metric]
        if r["low"] <= value <= r["high"]:
            continue
        too_low = value < r["low"]
        gap = r["low"] - value if too_low else value - r["high"]
        issues.append({
            "metric": metric,
            "direction": "too_low" if too_low else "too_high",
            "value": value,
            "low": r["low"],
            "high": r["high"],
            # Code picks the goal: the nearest edge of the range.
            "target": r["low"] if too_low else r["high"],
            "gap": round(gap, 2),
            # Divide by range width so degrees and mph can be compared.
            "severity": round(gap / (r["high"] - r["low"]), 3),
        })
    return sorted(issues, key=lambda i: i["severity"], reverse=True)[:top]
