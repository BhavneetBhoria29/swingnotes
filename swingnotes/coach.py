"""Step 2: a local model writes the note. Unsafe notes fall back to a template."""
import json
import os
import time
from typing import Literal

import httpx
from pydantic import BaseModel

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


class Advice(BaseModel):
    """All the model has to write. Code already knows the metric and direction."""
    advice: str


SYSTEM = """You write short notes for a golf coach in {language}.
Write one or two plain sentences that tell the player to move from the current value to the target.
Name the target. Use no other numbers. Do not mention injuries or medical topics."""

# Made-up metrics, so the model copies the style and not the content.
EXAMPLES = {
    "en": [
        ("Stance width (distance between the feet)\nNow: 62 cm\nTarget: 55 cm\nChange: decrease",
         "Your stance width is 62 cm, so bring it down to 55 cm. Set your feet a little closer together."),
        ("Knee flex (how far the knees bend at address)\nNow: 14 degrees\nTarget: 20 degrees\nChange: increase",
         "Your knee flex is 14 degrees, so increase it to 20 degrees. Sit a little deeper as you set up."),
    ],
    "de": [
        ("Standbreite (distance between the feet)\nNow: 62 cm\nTarget: 55 cm\nChange: decrease",
         "Deine Standbreite liegt bei 62 cm, reduziere sie auf 55 cm. Stell die Füße etwas enger zusammen."),
        ("Kniebeugung (how far the knees bend at address)\nNow: 14 degrees\nTarget: 20 degrees\nChange: increase",
         "Deine Kniebeugung liegt bei 14 Grad, erhöhe sie auf 20 Grad. Geh beim Ansprechen etwas tiefer."),
    ],
}


def build_messages(issue: dict, lang: str) -> list[dict]:
    """One finding per request, written as plain text."""
    r = RANGES[issue["metric"]]
    change = "increase" if issue["direction"] == "too_low" else "decrease"
    finding = (f"{r[lang][0].upper()}{r[lang][1:]} ({r['meaning']})\n"
               f"Now: {issue['value']} {r['unit']}\n"
               f"Target: {issue['target']} {r['unit']}\n"
               f"Change: {change}")
    language = {"en": "English", "de": "German"}[lang]
    messages = [{"role": "system", "content": SYSTEM.format(language=language)}]
    for question, answer in EXAMPLES[lang]:
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant",
                         "content": json.dumps({"advice": answer}, ensure_ascii=False)})
    return messages + [{"role": "user", "content": finding}]


def ask_model(client: httpx.Client, model: str, messages: list[dict]) -> str:
    response = client.post(f"{OLLAMA_URL}/api/chat", json={
        "model": model,
        "messages": messages,
        "format": Advice.model_json_schema(),  # forces valid JSON in our shape
        "stream": False,
        "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 150},
    })
    response.raise_for_status()
    return response.json()["message"]["content"]


def parse_note(raw: str, issues: list[dict]) -> dict:
    """Read a saved answer from any version. Raises ValueError if it's broken."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    if "points" not in data:  # v4 used one field per metric
        directions = {i["metric"]: i["direction"] for i in issues}
        data = {"points": [{"metric": m, "direction": directions.get(m), "advice": text}
                           for m, text in data.items()]}
    return Note.model_validate(data).model_dump()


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
        answers = [ask_model(client, model, build_messages(i, lang)) for i in issues]
    finally:
        if own_client:
            client.close()
    result["seconds"] = round(time.perf_counter() - start, 2)

    try:
        note = {"points": [{"metric": i["metric"], "direction": i["direction"],
                            "advice": Advice.model_validate_json(a).advice}
                           for i, a in zip(issues, answers)]}
        raw = json.dumps(note, ensure_ascii=False)
        problems = check(note, issues)
    except ValueError:  # covers broken JSON and wrong types
        note, raw, problems = None, "\n".join(answers), ["invalid_json"]

    result["problems"] = problems
    result["raw"] = raw  # kept so you can read what failed
    result["source"] = "template" if problems else "model"
    result["note"] = template_note(issues, lang) if problems else note
    return result
