import json
from pathlib import Path

import httpx
import pytest

from swingnotes.analysis import find_issues
from swingnotes.coach import build_messages, coach, parse_note, schema_for, template_note
from swingnotes.guard import check

GOOD = {"shoulder_turn_deg": 90, "hip_turn_deg": 42, "tempo_ratio": 3.0, "clubhead_speed_mph": 95}
BAD = {**GOOD, "shoulder_turn_deg": 70, "tempo_ratio": 2.2}


def fake_model(points):
    def reply(request):
        return httpx.Response(200, json={"message": {"content": json.dumps({"points": points})}})
    return httpx.Client(transport=httpx.MockTransport(reply))


def test_finds_every_planted_issue():
    for row in json.loads(Path("data/swings.json").read_text()):
        assert {i["metric"]: i["direction"] for i in find_issues(row["swing"])} == row["expected"]


def test_clean_swing_never_calls_model():
    def fail(request):
        raise AssertionError("model was called")
    client = httpx.Client(transport=httpx.MockTransport(fail))
    assert coach(GOOD, client=client)["source"] == "none"


@pytest.mark.parametrize("lang", ["en", "de"])
def test_template_passes_its_own_guard(lang):
    issues = find_issues(BAD)
    assert check(template_note(issues, lang), issues) == []


def test_good_note_is_used():
    points = template_note(find_issues(BAD), "en")["points"]
    assert coach(BAD, client=fake_model(points))["source"] == "model"


@pytest.mark.parametrize("change, problem", [
    ({"advice": "Turn 15 degrees more."}, "invented_number"),
    ({"direction": "too_high"}, "wrong_direction"),
    ({"metric": "hip_turn_deg"}, "wrong_metrics"),
])
def test_bad_note_falls_back(change, problem):
    points = template_note(find_issues(BAD), "en")["points"]
    points[0] = {**points[0], **change}
    result = coach(BAD, client=fake_model(points))
    assert problem in result["problems"]
    assert result["source"] == "template"


def test_german_decimal_comma():
    issues = find_issues({**GOOD, "tempo_ratio": 2.2})
    note = {"points": [{"metric": "tempo_ratio", "direction": "too_low",
                        "advice": "Dein Tempo liegt bei 2,2."}]}
    assert check(note, issues) == []


def tempo_note(advice):
    return {"points": [{"metric": "tempo_ratio", "direction": "too_low", "advice": advice}]}


@pytest.mark.parametrize("advice, expected", [
    ("Aim for between 2.5 and 3.5 to 1.", []),        # real Gemma note, wrongly rejected before
    ("Aim for 2.5:1.", []),
    ("Increase it to 1.5.", ["invented_number"]),     # must not be mistaken for "to 1"
    ("Increase it to around 3.0.", ["invented_number"]),
])
def test_ratio_notation(advice, expected):
    assert check(tempo_note(advice), find_issues({**GOOD, "tempo_ratio": 2.3})) == expected


def test_wrong_end_of_range():
    # Real Gemma note that passed before: 80 is the minimum, not the maximum.
    issues = find_issues({**GOOD, "shoulder_turn_deg": 104.7})
    note = {"points": [{"metric": "shoulder_turn_deg", "direction": "too_high",
                        "advice": "Reduce your shoulder turn to a maximum of 80 degrees."}]}
    assert check(note, issues) == ["wrong_target"]


def test_duplicate_point():
    issues = find_issues({**GOOD, "shoulder_turn_deg": 70})
    point = template_note(issues, "en")["points"][0]
    assert check({"points": [point, point]}, issues) == ["duplicate_point"]


def test_prompt_explains_each_metric():
    prompt = build_messages(find_issues(BAD), "en")[1]["content"]
    assert "backswing time divided by downswing time" in prompt


def test_model_sees_the_target_but_not_the_range():
    prompt = build_messages(find_issues({**GOOD, "tempo_ratio": 4.1}), "en")[1]["content"]
    assert '"target_value": 3.5' in prompt
    assert "2.5" not in prompt


@pytest.mark.parametrize("advice, expected", [
    ("Aim for a tempo ratio of 3.5 to 4.1.", ["wrong_target"]),  # real Llama note that passed
    ("Bring it down from 4.1 to 3.5.", []),
])
def test_current_value_is_not_a_target(advice, expected):
    issues = find_issues({**GOOD, "tempo_ratio": 4.1})
    note = {"points": [{"metric": "tempo_ratio", "direction": "too_high", "advice": advice}]}
    assert check(note, issues) == expected


@pytest.mark.parametrize("change, advice, expected", [
    # Real notes that passed v3
    ({"hip_turn_deg": 57.5}, "Increase your hip turn to 50 degrees.", ["wrong_advice"]),
    ({"tempo_ratio": 4.1}, "Slow down your backswing to 3.5 to 1 ratio.", ["wrong_advice"]),
    # Correct notes that must still pass
    ({"hip_turn_deg": 57.5}, "Reduce your hip turn to 50 degrees to increase control.", []),
    ({"clubhead_speed_mph": 119.6}, "Slow down your swing to 105 mph.", []),
    ({"tempo_ratio": 4.1}, "Increase your downswing time to reach 3.5.", []),
    ({"tempo_ratio": 2.1}, "Slow down your backswing to reach 2.5.", []),
])
def test_advice_points_the_right_way(change, advice, expected):
    issues = find_issues({**GOOD, **change})
    raw = json.dumps({issues[0]["metric"]: advice})
    assert check(parse_note(raw, issues), issues) == expected


def test_schema_has_one_field_per_finding():
    issues = find_issues(BAD)
    assert schema_for(issues)["required"] == ["shoulder_turn_deg", "tempo_ratio"]


@pytest.mark.parametrize("raw", ["not json", "[]", '{"tempo_ratio": 3}'])
def test_broken_answers_fall_back(raw):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"message": {"content": raw}})))
    result = coach(BAD, client=client)
    assert (result["source"], result["problems"]) == ("template", ["invalid_json"])
