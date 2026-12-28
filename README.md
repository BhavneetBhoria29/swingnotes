# SwingNotes

Turns golf swing measurements into short coaching notes with a model that runs locally.

**Demo only.** The swings are synthetic. The reference ranges are placeholders, not coaching advice.

## How it works

1. Python compares each measurement with a range and picks the two biggest issues.
2. A local model (through Ollama) explains them in English or German.
3. A guard rejects notes with a wrong metric, wrong direction or a number that isn't in the data.
4. Rejected notes are replaced by a fixed template.

## Run it

```bash
ollama pull llama3.2:3b
ollama pull gemma3:4b
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
python evaluate.py --lang en
python evaluate.py --lang de
uvicorn swingnotes.api:app
```

Then open http://localhost:8000/docs.

## Results

Not measured yet. Add the numbers from `evaluate.py` here.

## Known limits

- The guard reads digits, not numbers written as words ("ten degrees").
- It can't tell whether the advice itself is good coaching. That needs a coach to review it.
- The swings are made from the same ranges the code checks, so finding the issues is not evidence of real accuracy.
