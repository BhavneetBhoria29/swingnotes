import json
from pathlib import Path

import httpx
import pytest

from swingnotes.analysis import find_issues
from swingnotes.coach import build_messages, coach, parse_note, template_note
from swingnotes.guard import check

GOOD = {"shoulder_turn_deg": 90, "hip_turn_deg": 42, "tempo_ratio": 3.0, "clubhead_speed_mph": 95}
BAD = {**GOOD, "shoulder_turn_deg": 70}


def fake_model(content):
    """A client that answers every request with the same text."""
    return httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"message": {"content": content}})))


def problems_for(change, advice):
    """Run the guard on one sentence about one changed metric."""
    issues = find_issues({**GOOD, **change})
    point = {"metric": issues[0]["metric"], "direction": issues[0]["direction"], "advice": advice}
    return check({"points": [point]}, issues)


# --- finding issues ---

def test_finds_every_planted_issue():
    for row in json.loads(Path("data/swings.json").read_text()):
        assert {i["metric"]: i["direction"] for i in find_issues(row["swing"])} == row["expected"]


# --- the guard. Most sentences are real model answers ---

@pytest.mark.parametrize("change, advice, expected", [
    # Good notes
    ({"tempo_ratio": 2.3}, "Adjust your tempo ratio to fall between 2.5 and 3.5 to 1.", []),
    ({"tempo_ratio": 2.2}, "Erhöhe dein Tempo von 2,2 auf 2,5.", []),
    ({"tempo_ratio": 4.1}, "Bring it down from 4.1 to 3.5.", []),
    ({"tempo_ratio": 4.1}, "Increase your downswing time to reach 3.5.", []),
    ({"tempo_ratio": 2.1}, "Slow down your backswing to reach 2.5.", []),
    ({"hip_turn_deg": 57.5}, "Reduce your hip turn to 50 degrees to increase control.", []),
    ({"clubhead_speed_mph": 119.6}, "Slow down your swing to 105 mph.", []),
    # Bad notes
    ({"tempo_ratio": 2.3}, "Increase it to 1.5.", ["invented_number"]),
    ({"tempo_ratio": 2.1}, "Increase your tempo ratio to around 3.0.", ["invented_number"]),
    ({"shoulder_turn_deg": 104.7}, "Reduce your shoulder turn to a maximum of 80 degrees.", ["wrong_target"]),
    ({"tempo_ratio": 4.1}, "Aim for a tempo ratio of 3.5 to 4.1.", ["wrong_target"]),
    ({"hip_turn_deg": 57.5}, "Increase your hip turn to 50 degrees.", ["wrong_advice"]),
    ({"tempo_ratio": 4.1}, "Slow down your backswing to 3.5 to 1 ratio.", ["wrong_advice"]),
    ({"hip_turn_deg": 57.5}, "strings should be removed from this response", ["missing_target"]),
    ({"shoulder_turn_deg": 104.7}, "> 100", ["unreadable"]),
    ({"hip_turn_deg": 57.5}, "{current_value} to {target_value} degrees of hip turn.", ["unreadable"]),
])
def test_guard(change, advice, expected):
    assert problems_for(change, advice) == expected


@pytest.mark.parametrize("lang", ["en", "de"])
def test_template_passes_its_own_guard(lang):
    for row in json.loads(Path("data/swings.json").read_text()):
        issues = find_issues(row["swing"])
        assert check(template_note(issues, lang), issues) == []


def test_duplicates_and_wrong_metrics():
    issues = find_issues(BAD)
    point = template_note(issues, "en")["points"][0]
    assert check({"points": [point, point]}, issues) == ["duplicate_point"]
    assert check({"points": [{**point, "metric": "hip_turn_deg"}]}, issues) == ["wrong_metrics"]


# --- the prompt ---

def test_model_sees_the_target_but_not_the_range():
    issue = find_issues({**GOOD, "tempo_ratio": 4.1})[0]
    prompt = build_messages(issue, "en")[-1]["content"]
    assert "backswing time divided by downswing time" in prompt
    assert "Target: 3.5" in prompt and "decrease" in prompt
    assert "2.5" not in prompt


# --- the whole flow ---

def test_clean_swing_never_calls_model():
    def fail(request):
        raise AssertionError("model was called")
    client = httpx.Client(transport=httpx.MockTransport(fail))
    assert coach(GOOD, client=client)["source"] == "none"


def test_good_note_is_used():
    result = coach(BAD, client=fake_model('{"advice": "Increase your shoulder turn to 80 degrees."}'))
    assert result["source"] == "model"
    assert parse_note(result["raw"], result["issues"]) == result["note"]


@pytest.mark.parametrize("answer, problem", [
    ('{"advice": "Turn 15 degrees more."}', "invented_number"),
    ("not json", "invalid_json"),
    ("[]", "invalid_json"),
    ('{"advice": 3}', "invalid_json"),
])
def test_bad_note_falls_back(answer, problem):
    result = coach(BAD, client=fake_model(answer))
    assert (result["source"], result["problems"]) == ("template", [problem])
