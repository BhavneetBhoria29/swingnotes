"""Step 2: a local model writes the note. Unsafe notes fall back to a template."""
import json
import os
import time

import httpx
from pydantic import BaseModel
from typing import Literal

from .analysis import RANGES, find_issues
from .guard import check

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODELS = ("llama3.2:3b", "gemma3:4b")  # small enough for 8 GB, run one at a time


class Point(BaseModel):
    metric: Literal["shoulder_turn_deg", "hip_turn_deg", "tempo_ratio", "clubhead_speed_mph"]
    direction: Literal["too_low", "too_high"]
    advice: str


class Note(BaseModel):
    points: list[Point]


SYSTEM = """You write short notes for a golf coach.
Rules:
- Write one advice for each finding, using its metric as the key.
- Each advice is one or two plain sentences in {language}.
- Tell the player to move from the current value to the target value.
- Only use those two numbers. Never add other numbers, ranges, reps or percentages.
- Do not mention injuries or medical topics."""


def build_messages(issues: list[dict], lang: str) -> list[dict]:
    findings = [
        {
            "metric": i["metric"],
            "name": RANGES[i["metric"]][lang],
            "unit": RANGES[i["metric"]]["unit"],
            "meaning": RANGES[i["metric"]]["meaning"],
            "change": "increase" if i["direction"] == "too_low" else "decrease",
            # The model never sees the range, so it can't pick the wrong end of it.
            "current_value": i["value"],
            "target_value": i["target"],
        }
        for i in issues
    ]
    language = {"en": "English", "de": "German"}[lang]
    return [
        {"role": "system", "content": SYSTEM.format(language=language)},
        {"role": "user", "content": "Findings:\n" + json.dumps(findings, ensure_ascii=False)},
    ]


def schema_for(issues: list[dict]) -> dict:
    """One text field per finding, so duplicates and wrong metrics can't happen."""
    metrics = [i["metric"] for i in issues]
    return {
        "type": "object",
        "properties": {m: {"type": "string"} for m in metrics},
        "required": metrics,
        "additionalProperties": False,
    }


def parse_note(raw: str, issues: list[dict]) -> dict:
    """Turn the model's answer into points. Raises ValueError if it can't."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    if "points" not in data:  # results saved before v4 already have points
        directions = {i["metric"]: i["direction"] for i in issues}
        data = {"points": [{"metric": m, "direction": directions.get(m), "advice": text}
                           for m, text in data.items()]}
    return Note.model_validate(data).model_dump()


def ask_model(client: httpx.Client, model: str, messages: list[dict], schema: dict) -> str:
    response = client.post(f"{OLLAMA_URL}/api/chat", json={
        "model": model,
        "messages": messages,
        "format": schema,  # forces valid JSON in our shape
        "stream": False,
        "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 400},
    })
    response.raise_for_status()
    return response.json()["message"]["content"]


def template_note(issues: list[dict], lang: str) -> dict:
    """Safe wording with no model involved."""
    text = {
        "en": "Your {name} is {value}, {word} the target range of {low} to {high}.",
        "de": "{name}: {value}, {word} dem Zielbereich von {low} bis {high}.",
    }[lang]
    words = {"en": {"too_low": "below", "too_high": "above"},
             "de": {"too_low": "unter", "too_high": "über"}}[lang]
    return {"points": [{
        "metric": i["metric"],
        "direction": i["direction"],
        "advice": text.format(name=RANGES[i["metric"]][lang], word=words[i["direction"]],
                              value=i["value"], low=i["low"], high=i["high"]),
    } for i in issues]}


def coach(swing: dict, model: str = MODELS[0], lang: str = "en",
          client: httpx.Client | None = None) -> dict:
    issues = find_issues(swing)
    result = {"issues": issues, "model": model, "source": "none",
              "problems": [], "seconds": 0.0, "note": {"points": []}}
    if not issues:
        return result  # nothing to explain, so don't call the model

    own_client = client is None
    client = client or httpx.Client(timeout=120)
    start = time.perf_counter()
    try:
        raw = ask_model(client, model, build_messages(issues, lang), schema_for(issues))
    finally:
        if own_client:
            client.close()
    result["seconds"] = round(time.perf_counter() - start, 2)

    try:
        note = parse_note(raw, issues)
        problems = check(note, issues)
    except ValueError:  # covers broken JSON and wrong types
        note, problems = None, ["invalid_json"]

    result["problems"] = problems
    result["raw"] = raw  # kept so you can read what failed
    result["source"] = "template" if problems else "model"
    result["note"] = template_note(issues, lang) if problems else note
    return result
