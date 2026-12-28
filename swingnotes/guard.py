"""Step 3: reject any model output that doesn't match the measured data."""
import re

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def numbers_in(text: str) -> list[float]:
    # Accept the German decimal comma: 2,4 means 2.4
    return [float(n.replace(",", ".")) for n in NUMBER.findall(text)]


def check(note: dict, issues: list[dict]) -> list[str]:
    """Return a list of problems. An empty list means the note passed."""
    problems = []
    expected = {i["metric"]: i for i in issues}
    points = note["points"]

    if sorted(p["metric"] for p in points) != sorted(expected):
        problems.append("wrong_metrics")

    for p in points:
        issue = expected.get(p["metric"])
        if issue is None:
            continue
        if p["direction"] != issue["direction"]:
            problems.append("wrong_direction")
        # A number must belong to THIS metric, not just appear somewhere.
        allowed = {float(issue[k]) for k in ("value", "low", "high", "gap")}
        if any(n not in allowed for n in numbers_in(p["advice"])):
            problems.append("invented_number")
    return problems
