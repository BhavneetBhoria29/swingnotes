# SwingNotes

Turns golf swing measurements into short coaching notes, using a small language model that runs entirely on a laptop. No swing data leaves the machine.

> **Demo only.** The swings are synthetic and the reference ranges are placeholders. Nothing here is coaching advice.

**Example**

Input: hip turn 29.5 degrees (range 35 to 50)

Output: *"Your hip turn is 29.5 degrees, so increase it to 35 degrees. Rotate your hips a bit further as you swing back."*

## How it works

1. **Python finds the issues.** It compares each measurement with a range, picks the two biggest problems and sets the target.
2. **A local model writes the sentence.** Each finding goes to Ollama as its own request.
3. **A guard checks the result.** It looks for invented numbers, wrong targets, advice that points the wrong way and unreadable text. It doesn't catch everything (see Results).
4. **Rejected notes become a fixed template,** so a failed check never reaches the user.

The main idea: code makes the decisions, and the model only does the wording.

## Results

Notes that passed the guard, out of 24 swings with a problem. All versions are scored with the same final guard.

| Version | What changed | Llama 3.2 3B | Gemma 3 4B |
|---|---|---|---|
| Baseline | Model gets the full range | 7 | 16 |
| v2 | Prompt rule for choosing the target | 10 | 12 |
| v3 | Code chooses the target | 15 | 21 |
| v4 | One JSON field per finding | 19 | 5 |
| v5 | One finding per request, plus two examples | 24 | 20 |
| **Final test** | **v5 on 24 new swings, run once** | **23** | **21** |

Median time per note in the final test: 1.27 s for Llama and 2.42 s for Gemma on an M4 MacBook Pro.

The baseline is harsh on Llama. 14 of its notes failed for not naming a target, which that prompt never asked for.

### What the pass rate hides

I read the passed notes from the final test as well. Four of Gemma's 21 give wrong advice: when the tempo ratio is too low, they say to lengthen the downswing, which lowers it further. The guard skips its direction check when a tempo note mentions the downswing. I left this unfixed so the final test stays a fair one.

Llama had no notes like that, so it is the default model.

## What I learned

- **Read the outputs, not just the score.** My first guard rejected a good note and passed several bad ones.
- **A prompt rule wasn't enough.** Told which limit to aim for, both models still often picked the wrong one, and Gemma's score fell from 16 to 12. Moving that choice into code raised both scores.
- **A higher score can mean worse notes.** In v4 Llama first scored 23 of 24, but "> 100" counted as a pass.

## Known limits

- The guard looks for certain words and digits. It misses unusual phrasing and numbers written as words.
- It can't tell whether a tip such as "keep your hips more upright" is good coaching. That needs a golf coach.
- The test swings are made from the same ranges the code checks, so finding the issues is not evidence of real-world accuracy.
- 24 swings is a small test. A difference of two or three notes between models may be chance.
- German is supported in the code but has not been tested with real models.

## Run it

Needs Python 3.10 or newer and [Ollama](https://ollama.com).

```bash
ollama pull llama3.2:3b
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
uvicorn swingnotes.api:app
```

Open http://localhost:8000/docs to try the API.

To repeat the final test, also run `ollama pull gemma3:4b`, then:

```bash
python make_data.py --seed 2027 --out data/swings_final.json
python evaluate.py --data data/swings_final.json --out data/final_en.json
python show_notes.py data/final_en.json
```

## Files

- `swingnotes/analysis.py`: finds the issues and sets the target
- `swingnotes/coach.py`: prompt, Ollama call and fallback
- `swingnotes/guard.py`: checks every note
- `evaluate.py`, `rescore.py`, `show_notes.py`: testing tools
- `data/`: synthetic swings and saved results for every version

