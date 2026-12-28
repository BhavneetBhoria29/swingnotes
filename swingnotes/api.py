"""Local API. Run: uvicorn swingnotes.api:app"""
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .coach import MODELS, coach

app = FastAPI(title="SwingNotes")


class Swing(BaseModel):
    shoulder_turn_deg: float = Field(ge=0, le=180)
    hip_turn_deg: float = Field(ge=0, le=120)
    tempo_ratio: float = Field(gt=0, le=10)
    clubhead_speed_mph: float = Field(gt=0, le=160)


@app.post("/notes")
def notes(swing: Swing, lang: Literal["en", "de"] = "en",
          model: Literal["llama3.2:3b", "gemma3:4b"] = MODELS[0]):
    try:
        result = coach(swing.model_dump(), model, lang)
    except httpx.HTTPStatusError as e:
        raise HTTPException(503, f"Ollama error {e.response.status_code}. Is {model} pulled?")
    except httpx.RequestError:
        raise HTTPException(503, "Can't reach Ollama. Is it running?")
    result.pop("raw", None)
    return result
