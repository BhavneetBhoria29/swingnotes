"""Step 3: reject any model output that doesn't match the measured data."""
import re

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# "3 to 1", "3 zu 1" and "3:1" are ways to write a ratio, so the 1 isn't a claim.
RATIO_SUFFIX = re.compile(r"\s*(?:to|zu|:)\s*1(?![.,]?\d)")
# The second number in "3.5 to 4.1", "3.5-4.1", "3,5 bis 4,1" or "3.5 and 4.1"
RANGE_END = re.compile(r"\d\s*(?:to|and|bis|und|-|–)\s*(\d+(?:[.,]\d+)?)")

UP = re.compile(r"\b(?:increas|rais|boost|erhöh|steiger|vergrößer)\w*", re.I)
DOWN = re.compile(r"\b(?:reduc|decreas|lower|limit|reduzier|verringer|senk|verkleiner)\w*", re.I)
# Tempo ratio is backswing time / downswing time, so a slower backswing raises it.
SLOWER_BACKSWING = re.compile(r"\bslow\w*\s+(?:down\s+)?(?:your\s+|the\s+)?backswing", re.I)
FASTER_BACKSWING = re.compile(
    r"\b(?:speed(?:ing)?\s+up|quicken|shorten|faster|quicker)\s+(?:your\s+|the\s+)?backswing", re.I)


def wrong_way(text: str, issue: dict) -> bool:
    """True if the sentence tells the player to change in the wrong direction."""
    too_high = issue["direction"] == "too_high"
    if issue["metric"] == "tempo_ratio":
        if (SLOWER_BACKSWING if too_high else FASTER_BACKSWING).search(text):
            return True
        if "downswing" in text.lower():
            return False  # changing the downswing moves the ratio the other way
    wrong, right = (UP, DOWN) if too_high else (DOWN, UP)
    # "Reduce your turn to increase control" is fine, so the right word wins.
    return bool(wrong.search(text)) and not right.search(text)


def numbers_in(text: str) -> list[float]:
    # Accept the German decimal comma: 2,4 means 2.4
    return [float(n.replace(",", ".")) for n in NUMBER.findall(text)]


def readable(text: str) -> bool:
    """False for leftovers such as "> 100", "{target_value}" or runaway text."""
    return not re.search(r"[{}<>\[\]]", text) and 3 <= len(text.split()) <= 60


def check_point(advice: str, issue: dict) -> list[str]:
    if not readable(advice):
        return ["unreadable"]
    problems = []
    text = RATIO_SUFFIX.sub("", advice) if issue["metric"] == "tempo_ratio" else advice
    numbers = set(numbers_in(text))

    # A number must belong to THIS metric, not just appear somewhere.
    if numbers - {float(issue[k]) for k in ("value", "low", "high", "gap")}:
        problems.append("invented_number")

    # Too high should aim for the top of the range, too low for the bottom.
    near, far = ("high", "low") if issue["direction"] == "too_high" else ("low", "high")
    target = float(issue[near])
    range_ends = {float(n.replace(",", ".")) for n in RANGE_END.findall(text)}
    if float(issue[far]) in numbers and target not in numbers:
        problems.append("wrong_target")
    # "Aim for 3.5 to 4.1" is wrong when 4.1 is the value being corrected.
    elif float(issue["value"]) in range_ends:
        problems.append("wrong_target")

    if wrong_way(advice, issue):
        problems.append("wrong_advice")
    if not problems and target not in numbers:
        problems.append("missing_target")
    return problems


def check(note: dict, issues: list[dict]) -> list[str]:
    """Return a list of problems. An empty list means the note passed."""
    problems = []
    expected = {i["metric"]: i for i in issues}
    metrics = [p["metric"] for p in note["points"]]

    if set(metrics) != set(expected):
        problems.append("wrong_metrics")
    if len(metrics) != len(set(metrics)):
        problems.append("duplicate_point")
    for p in note["points"]:
        issue = expected.get(p["metric"])
        if issue is None:
            continue
        if p["direction"] != issue["direction"]:
            problems.append("wrong_direction")
        problems += check_point(p["advice"], issue)
    return problems
