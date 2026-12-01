"""Character Voice Studio API.

Run from backend/:  .venv/bin/uvicorn app.main:app --reload --port 8000
"""

import csv
import io
import json
import time
import zipfile
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, voice
from .config import (BUDGET_USD, FRONTEND_DIST, MAX_RETRIES, MODAL_APP, OPENAI_API_KEY, PREVIEW_DIR,
                     RATE_LIMIT_CALLS, STORAGE, UPLOAD_DIR, VOICE_DIR)
from .emotions import CFG_RANGE, EXAG_RANGE, clamp, emotion_names, normalize, settings_for

app = FastAPI(title="Character Voice Studio")
app.mount("/audio", StaticFiles(directory=STORAGE / "audio"), name="audio")
app.mount("/previews", StaticFiles(directory=PREVIEW_DIR), name="previews")

# Lines left mid-generation by a server restart can never finish; hand them back to the user.
with db.tx() as _c:
    _c.execute("UPDATE lines SET status = 'error', error = 'Interrupted by a server restart' WHERE status = 'gen'")


# ---------- serialisation ----------

def line_out(l: dict) -> dict:
    take = db.row("SELECT * FROM takes WHERE line_id = ? AND version = ?", (l["id"], l["ver"])) if l["ver"] else None
    return {
        "id": l["id"], "ch": l["ch"], "text": l["text"], "emo": l["emo"], "norm": l["norm"], "del": l["del"],
        "ex": l["ex"], "cfg": l["cfg"],
        "st": l["status"], "ver": l["ver"], "app": bool(l["ver"]) and l["approved_ver"] == l["ver"],
        "error": l["error"],
        "audio": f"/{take['file']}" if take else None,
        "take": {k: take[k] for k in ("duration_s", "gpu_s", "gpu", "usd", "voice", "exaggeration", "cfg_weight",
                                     "attempts", "text", "norm", "del")} if take else None,
    }


def char_out(c: dict) -> dict:
    return {"id": c["id"], "name": c["name"], "role": c["role"], "look": c["look"], "pers": c["pers"],
            "av": c["av"], "speaks": bool(c["speaks"])}


def voice_out(c: dict) -> dict:
    _, label = voice.reference_for(c)
    return {"m": c["voice_mode"], "pre": c["preset"], "consent": bool(c["consent"]), "ok": bool(c["voice_ok"]),
            "file": c["ref_name"], "source": label}


def costs_out() -> dict:
    total = db.row("SELECT COALESCE(SUM(usd),0) AS usd, COALESCE(SUM(seconds),0) AS s, COUNT(*) AS n FROM costs")
    by_step = db.rows("SELECT step, COUNT(*) AS calls, SUM(seconds) AS seconds, SUM(usd) AS usd FROM costs GROUP BY step")
    by_shot = db.rows(
        "SELECT shot_id, COUNT(*) AS calls, SUM(seconds) AS seconds, SUM(usd) AS usd FROM costs "
        "WHERE shot_id IS NOT NULL GROUP BY shot_id ORDER BY shot_id")
    return {"total_usd": round(total["usd"], 4), "gpu_seconds": round(total["s"], 1), "calls": total["n"],
            "by_step": by_step, "by_shot": by_shot}


def lines_all():
    return [line_out(l) for l in db.rows("SELECT * FROM lines ORDER BY ord")]


def state():
    chars = db.rows("SELECT * FROM characters ORDER BY ord")
    return {
        "meta": db.meta(),
        "chars": [char_out(c) for c in chars],
        "voices": {c["id"]: voice_out(c) for c in chars if c["speaks"]},
        "lines": lines_all(),
        "emotions": emotion_names(),
        "emotion_settings": {k: settings_for(k) for k in emotion_names()},
        "ranges": {"exaggeration": EXAG_RANGE, "cfg_weight": CFG_RANGE},
        "costs": costs_out(),
    }


def get_line(line_id):
    l = db.row("SELECT * FROM lines WHERE id = ?", (line_id,))
    if not l:
        raise HTTPException(404, f"No line {line_id}")
    return l


def get_char(char_id):
    c = db.row("SELECT * FROM characters WHERE id = ?", (char_id,))
    if not c:
        raise HTTPException(404, f"No character {char_id}")
    return c


# ---------- spend guards (the live link is public) ----------

_calls: dict[str, deque] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def _guard(request: Request, n: int = 1):
    """Refuse GPU work once the budget is spent, or when one visitor sends too many calls."""
    spent = db.row("SELECT COALESCE(SUM(usd),0) AS usd FROM costs")["usd"]
    if spent + 0.002 * n > BUDGET_USD:
        raise HTTPException(402, f"The demo budget of ${BUDGET_USD:.2f} is used up, so new generations are paused. "
                                 "Existing lines can still be played, approved and exported.")
    q, now = _calls[_client_ip(request)], time.time()
    while q and q[0] < now - 600:
        q.popleft()
    if len(q) + n > RATE_LIMIT_CALLS:
        raise HTTPException(429, "Too many generations from you in the last 10 minutes. Please wait a few minutes.")
    q.extend([now] * n)


# ---------- project ----------

@app.get("/api/health")
def health():
    return {"ok": True, "modal_app": MODAL_APP, "openai_key_set": bool(OPENAI_API_KEY), "max_retries": MAX_RETRIES,
            "budget_usd": BUDGET_USD}


@app.get("/api/state")
def get_state():
    if not db.is_loaded():
        raise HTTPException(404, "No planner loaded yet")
    return state()


@app.post("/api/planner")
async def upload_planner(file: UploadFile | None = File(None), reset: bool = Form(False)):
    """Load a Shot Planner. Preview build: the PDF is stored, the sample planner is loaded."""
    source = "sample"
    if file is not None and file.filename:
        (UPLOAD_DIR / Path(file.filename).name).write_bytes(await file.read())
        source = f"upload:{Path(file.filename).name} (parsed as sample)"
    if reset or not db.is_loaded():
        db.load_sample(source)
    return state()


class CharIn(BaseModel):
    id: str
    name: str
    role: str
    look: str
    pers: str


class LineIn(BaseModel):
    id: str
    text: str
    emo: str


class AnalysisIn(BaseModel):
    chars: list[CharIn]
    lines: list[LineIn]


@app.put("/api/analysis")
def save_analysis(body: AnalysisIn):
    """Save edits from the Analysis screen. Changed words or emotion make the audio stale."""
    with db.tx() as c:
        for ch in body.chars:
            c.execute("UPDATE characters SET name=?, role=?, look=?, pers=? WHERE id=?",
                      (ch.name, ch.role, ch.look, ch.pers, ch.id))
        for ln in body.lines:
            old = get_line(ln.id)
            if old["text"] == ln.text and old["emo"] == ln.emo:
                continue
            stale = old["status"] != "gen"
            c.execute("UPDATE lines SET text=?, emo=?, norm=?" + (", ex=NULL, cfg=NULL" if old["emo"] != ln.emo else "")
                      + (", status='idle'" if stale else "") + " WHERE id=?",
                      (ln.text, ln.emo, normalize(ln.emo, old["norm"]), ln.id))
    return state()


# ---------- voices ----------

class VoiceIn(BaseModel):
    m: str
    pre: str | None = None
    consent: bool = False


@app.post("/api/voices/{char_id}/sample")
async def upload_sample(char_id: str, file: UploadFile = File(...), mode: str = Form("up")):
    get_char(char_id)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Voice sample must be under 10 MB")
    ext = Path(file.filename or "").suffix or ".webm"
    rel = Path("voices") / f"{char_id}{ext}"
    for old in VOICE_DIR.glob(f"{char_id}.*"):
        old.unlink()
    (STORAGE / rel).write_bytes(data)
    name = file.filename if mode == "up" else "microphone recording"
    with db.tx() as c:
        c.execute("UPDATE characters SET voice_mode=?, ref_file=?, ref_name=?, voice_ok=0 WHERE id=?",
                  (mode, str(rel), name, char_id))
    return voice_out(get_char(char_id))


@app.put("/api/voices/{char_id}")
def set_voice(char_id: str, body: VoiceIn):
    """Change mode or preset. Any change needs approving again."""
    get_char(char_id)
    with db.tx() as c:
        c.execute("UPDATE characters SET voice_mode=?, preset=COALESCE(?, preset), consent=?, voice_ok=0 WHERE id=?",
                  (body.m, body.pre, int(body.consent), char_id))
    return voice_out(get_char(char_id))


@app.post("/api/voices/{char_id}/approve")
def approve_voice(char_id: str, body: VoiceIn):
    ch = get_char(char_id)
    if body.m == "preset" and not body.pre:
        raise HTTPException(400, "Choose a preset voice first")
    if body.m in ("up", "rec"):
        if not body.consent:
            raise HTTPException(400, "Confirm you have the rights and consent to use this voice")
        if not ch["ref_file"] or ch["voice_mode"] != body.m:
            raise HTTPException(400, "Add a voice sample first")
    with db.tx() as c:
        c.execute("UPDATE characters SET voice_mode=?, preset=COALESCE(?, preset), consent=?, voice_ok=1 WHERE id=?",
                  (body.m, body.pre, int(body.consent), char_id))
    return voice_out(get_char(char_id))


@app.post("/api/voices/{char_id}/preview")
def preview_voice(char_id: str, body: VoiceIn, request: Request):
    """Speak a short hello in the chosen voice. Runs on Modal, so it is logged as a cost."""
    _guard(request)
    ch = dict(get_char(char_id))
    ch.update(voice_mode=body.m, preset=body.pre or ch["preset"])
    try:
        r = voice.synthesize(f"Hello, I am {ch['name']}.", "neutral", "", ch)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    name = f"{char_id}-{int(time.time())}.mp3"
    for old in PREVIEW_DIR.glob(f"{char_id}-*.mp3"):
        old.unlink()
    (PREVIEW_DIR / name).write_bytes(r["mp3"])
    db.log_cost("preview", "modal", f"{r['gpu']} · {r['voice']} · {char_id}", r["gpu_s"], r["usd"])
    return {"audio": f"/previews/{name}", "source": r["voice"], "usd": r["usd"], "gpu_s": r["gpu_s"]}


# ---------- dialogue ----------

def _start(line_id: str):
    with db.tx() as c:
        c.execute("UPDATE lines SET status='gen', error=NULL WHERE id=?", (line_id,))
    voice.submit(line_id)


def _voices_ready():
    missing = [c["name"] for c in db.rows("SELECT * FROM characters WHERE speaks=1 AND voice_ok=0")]
    if missing:
        raise HTTPException(400, f"Approve these voices first: {', '.join(missing)}")


@app.get("/api/lines")
def list_lines():
    return {"lines": lines_all(), "costs": costs_out()}


@app.post("/api/lines/{line_id}/generate")
def generate(line_id: str, request: Request, body: dict | None = None):
    """Generate (or regenerate) one line, optionally with a new emotion and delivery."""
    _voices_ready()
    l = get_line(line_id)
    if l["status"] == "gen":
        raise HTTPException(409, "Already generating")
    _guard(request)
    body = body or {}
    with db.tx() as c:
        if body.get("norm"):
            c.execute("UPDATE lines SET norm=? WHERE id=?", (normalize(body["norm"], l["norm"]), line_id))
        if body.get("del") is not None:
            c.execute("UPDATE lines SET del=? WHERE id=?", (body["del"], line_id))
        if "ex" in body or "cfg" in body:  # Fine-tune: numbers set custom values, null goes back to the preset
            ex, cfg = body.get("ex"), body.get("cfg")
            c.execute("UPDATE lines SET ex=?, cfg=? WHERE id=?",
                      (None if ex is None else clamp(ex, EXAG_RANGE), None if cfg is None else clamp(cfg, CFG_RANGE), line_id))
    _start(line_id)
    return line_out(get_line(line_id))


@app.post("/api/generate-all")
def generate_all(request: Request):
    """Only lines with no current audio (new, edited or failed). Approved takes are never regenerated."""
    _voices_ready()
    todo = [l["id"] for l in db.rows("SELECT id FROM lines WHERE status IN ('idle','error') ORDER BY ord")]
    if todo:
        _guard(request, len(todo))
    for line_id in todo:
        _start(line_id)
    return {"started": todo, "lines": lines_all()}


class ApproveIn(BaseModel):
    approved: bool = True


@app.post("/api/lines/{line_id}/approve")
def approve_line(line_id: str, body: ApproveIn):
    l = get_line(line_id)
    if l["status"] != "ready":
        raise HTTPException(400, "Generate this line before approving it")
    with db.tx() as c:
        c.execute("UPDATE lines SET approved_ver=? WHERE id=?", (l["ver"] if body.approved else 0, line_id))
    return line_out(get_line(line_id))


# ---------- costs and export ----------

@app.get("/api/costs")
def costs():
    return costs_out()


def manifest() -> dict:
    assets = []
    for l in db.rows("SELECT * FROM lines WHERE approved_ver > 0 AND approved_ver = ver ORDER BY ord"):
        t = db.row("SELECT * FROM takes WHERE line_id=? AND version=?", (l["id"], l["approved_ver"]))
        shot_cost = db.row("SELECT COALESCE(SUM(usd),0) AS usd, COALESCE(SUM(seconds),0) AS s FROM costs WHERE line_id=?",
                           (l["id"],))
        assets.append({
            "dialogue_id": l["id"], "scene_id": l["id"][:3], "shot_id": l["id"], "character_id": l["ch"],
            "version": t["version"], "text": t["text"], "emotion": t["norm"], "emotion_label": l["emo"],
            "delivery": t["del"], "file": t["file"], "duration_s": t["duration_s"],
            "voice": t["voice"], "approval_status": "approved",
            "cost": {"gpu_seconds_all_takes": round(shot_cost["s"], 2), "usd_all_takes": round(shot_cost["usd"], 6)},
        })
    m = db.meta()
    return {"schema_version": "1.0.0", "project": m.get("title"), "track": "03-voice",
            "total_lines": db.row("SELECT COUNT(*) AS n FROM lines")["n"], "assets": assets,
            "costs": costs_out()}


@app.get("/api/manifest")
def get_manifest():
    return manifest()


@app.get("/api/export")
def export():
    """Zip of approved MP3s, manifest.json and costs.csv: the Track 4 hand-off and the outputs folder."""
    m = manifest()
    if not m["assets"]:
        raise HTTPException(400, "Approve at least one line first")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(m, indent=2, ensure_ascii=False))
        for a in m["assets"]:
            z.write(STORAGE / a["file"], a["file"])
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["ts", "shot_id", "line_id", "step", "provider", "detail", "seconds", "usd"])
        for r in db.rows("SELECT * FROM costs ORDER BY id"):
            w.writerow([r["ts"], r["shot_id"], r["line_id"], r["step"], r["provider"], r["detail"], r["seconds"], r["usd"]])
        z.writestr("costs.csv", out.getvalue())
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="track3-voice-lines.zip"'})


# The live app serves the built React UI from the same address. Mounted last so /api routes win.
if FRONTEND_DIST and Path(FRONTEND_DIST).is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="ui")
