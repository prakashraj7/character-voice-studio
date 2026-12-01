# Character Voice Studio

Track 3 (Voice) of the Gyan Builds AI Matrix "Script to Screen" hackathon. It takes an approved Shot Planner, casts a voice for each character, generates every dialogue line in its directed emotion with **Chatterbox on Modal**, lets a person approve or regenerate single lines, logs the cost of every call, and exports the approved MP3s for Track 4.

**Live app:** https://kalaivananramesh1016--character-voice-studio-web-web-ui.us-east.modal.run
(The first visit after a quiet spell takes a few seconds to wake up. The first voice generation can take up to a minute while a GPU starts.)

```
React UI (Vite, :5173) ──/api──▶ FastAPI + SQLite (:8000) ──▶ Modal: Chatterbox on L4/A10G GPU
                                        │
                                        └── storage/audio/S01/S01_SH02/v1.mp3, costs, takes
```

## Keys needed

| Key | Where it goes | Used for |
|---|---|---|
| Modal token (ID + secret) | `modal setup` or `modal token set`, saved in `~/.modal.toml` | Running Chatterbox on a GPU |
| `OPENAI_API_KEY` (optional) | `backend/.env` (copy from `.env.example`) | The AI review, not connected yet |

No key is stored in this repo. `.env` is git-ignored.

## Setup

You need Node 18+, Python 3.11 and a Modal account.

```bash
cd backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/modal setup                      # or: modal token set --token-id … --token-secret … --profile=…
.venv/bin/modal deploy modal_app/voice_app.py
cp .env.example .env                       # optional for now; OPENAI_API_KEY is for the AI review
```

```bash
cd character-voice-studio
npm install
```

## Run

Run the backend and the frontend in two terminals:

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8000 --reload
```

```bash
cd character-voice-studio && npm run dev
```

Open http://localhost:5173.

Test Chatterbox alone, without the UI:

```bash
cd backend && .venv/bin/modal run modal_app/voice_app.py --text "Wolf! Please, this time it's real!" --emotion panicked
```

## Deploy the live app

The UI and the backend run together on one small Modal CPU container. Data lives on the `voice-studio-data` Volume.

```bash
cd character-voice-studio && npm run build
cd ../backend && .venv/bin/modal deploy modal_app/web_app.py
```

Because the link is public, two guards protect the credit (set in `modal_app/web_app.py`):
- `BUDGET_USD` (default $3): once logged GPU spend reaches it, new generations stop with a clear message.
- `RATE_LIMIT_CALLS` (default 40): the most GPU calls one visitor can make in 10 minutes.

## Workflow

1. **Upload**: load the Shot Planner.
2. **Analysis**: edit characters, lines and emotions. Changing a line's words or emotion marks its audio stale.
3. **Voices**: for each speaking character, upload a consented sample, record one, or pick a preset. Preview it on Modal, then approve.
4. **Dialogue**: "Generate missing lines" only runs lines that have no current audio. Then play each line, regenerate a single line with a new emotion or delivery, and approve it. The cost bar shows total spend, GPU seconds and cost per line.
5. **Export**: a zip of the approved MP3s plus `manifest.json` (keyed by scene, shot and character IDs) and `costs.csv`.

## How emotion is controlled

Chatterbox has no text "style" prompt, so each emotion maps to `exaggeration` (intensity) and `cfg_weight` (pace) in `backend/modal_app/voice_app.py` (`EMOTION_SETTINGS`). Words in the delivery note such as "shouted", "voice cracking" or "soft" nudge those values (`backend/app/emotions.py`). Every take stores the exact settings it used.

**Fine-tune:** in Dialogue → Regenerate, tick *Fine-tune* to set **Intensity** (exaggeration, 0.25–2.0) and **Pace** (cfg_weight, 0.2–1.0) yourself, the same ranges as the Chatterbox demo. These replace the emotion preset for that line. The `dramatic` emotion is a ready-made 1.75 / 0.85: high intensity with slow, deliberate pacing.

## Hackathon rules, as implemented

- **Every model call is logged**: GPU seconds and estimated USD per call, per shot (`costs` table, `/api/costs`, `costs.csv`).
- **A person approves before expensive steps**: voices must be approved before any line is generated, and bulk generation is a button press, never automatic.
- **Keys stay private**: `.env` and `storage/` are git-ignored, and the Modal login lives in `~/.modal.toml`.
- **Retries are capped**: `MAX_RETRIES` (default 1). After that, the line shows an error and a "Try again" button.

## Layout

- `backend/modal_app/voice_app.py`: Chatterbox on Modal, with emotion settings.
- `backend/modal_app/web_app.py`: the live app (UI + API) on Modal.
- `backend/app/main.py`: the API. `voice.py` handles jobs and Modal calls, `db.py` handles SQLite, `emotions.py` maps emotions to settings.
- `backend/app/sample_planner.json`: the parsed sample planner.
- `backend/samples/voices/presets/`: put `kid.wav`, `eld.wav`, `smi.wav` and `nar.wav` here to give presets real voices.
- `character-voice-studio/src/`: the React UI, with one component per step. `api.js` is the backend client.

## Known limitations

- **PDF parsing**: an uploaded PDF is stored, but the sample planner is what gets loaded.
- **AI review**: the OpenAI audio review isn't connected yet; a person reviews every line.
- **Preset voices**: without reference clips in `samples/voices/presets/`, every preset uses Chatterbox's built-in voice.
- **Cost figures**: costs count GPU time inside each call. Modal also bills cold starts and the 5-minute idle window, so the real bill is higher.
