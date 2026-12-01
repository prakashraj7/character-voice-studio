"""Calls Chatterbox on Modal, saves takes, logs cost. Runs jobs on a small thread pool."""

import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import modal

from . import db
from .config import MAX_PARALLEL, MAX_RETRIES, MODAL_APP, MODAL_CLASS, PRESET_DIR, STORAGE, gpu_price
from .emotions import settings_for

executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
_voice = None


def voice_service():
    global _voice
    if _voice is None:
        _voice = modal.Cls.from_name(MODAL_APP, MODAL_CLASS)()
    return _voice


def reference_for(char: dict) -> tuple[bytes | None, str]:
    """The voice clip a character is cloned from, and a label for the UI."""
    mode = char.get("voice_mode")
    if mode in ("up", "rec") and char.get("ref_file"):
        p = STORAGE / char["ref_file"]
        if p.exists():
            return p.read_bytes(), f"sample: {char.get('ref_name') or p.name}"
    if mode == "preset" and char.get("preset"):
        for ext in (".wav", ".mp3", ".m4a", ".flac"):
            p = PRESET_DIR / f"{char['preset']}{ext}"
            if p.exists():
                return p.read_bytes(), f"preset: {p.name}"
    return None, "built-in Chatterbox voice"


def synthesize(text: str, norm: str, delivery: str, char: dict, ex: float | None = None, cfg: float | None = None) -> dict:
    """One line through Chatterbox, retried at most MAX_RETRIES times."""
    ref, ref_label = reference_for(char)
    settings = settings_for(norm, delivery, ex, cfg)
    last_err = None
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            t = time.time()
            r = voice_service().generate.remote(text=text, emotion=norm, reference_audio=ref, **settings)
            r.update(attempts=attempt, voice=ref_label, wall_s=round(time.time() - t, 2),
                     usd=round(r["gpu_s"] * gpu_price(r["gpu"]), 6))
            return r
        except Exception as e:  # noqa: BLE001 - any Modal/network failure counts as an attempt
            last_err = e
            traceback.print_exc()
    raise RuntimeError(f"Voice generation failed after {MAX_RETRIES + 1} attempts: {last_err}")


def generate_line(line_id: str):
    line = db.row("SELECT * FROM lines WHERE id = ?", (line_id,))
    char = db.row("SELECT * FROM characters WHERE id = ?", (line["ch"],))
    try:
        r = synthesize(line["text"], line["norm"], line["del"], char, line["ex"], line["cfg"])
    except Exception as e:  # noqa: BLE001
        with db.tx() as c:
            c.execute("UPDATE lines SET status = 'error', error = ? WHERE id = ?", (str(e)[:300], line_id))
        return

    version = db.row("SELECT COALESCE(MAX(version), 0) + 1 AS v FROM takes WHERE line_id = ?", (line_id,))["v"]
    rel = Path("audio") / line_id[:3] / line_id / f"v{version}.mp3"
    (STORAGE / rel).parent.mkdir(parents=True, exist_ok=True)
    (STORAGE / rel).write_bytes(r["mp3"])

    s = r["settings"]
    with db.tx() as c:
        c.execute(
            """INSERT INTO takes (line_id, version, file, text, norm, del, voice, exaggeration, cfg_weight,
                                  duration_s, gpu_s, gpu, usd, attempts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (line_id, version, str(rel), line["text"], line["norm"], line["del"], r["voice"], s["exaggeration"],
             s["cfg_weight"], r["duration_s"], r["gpu_s"], r["gpu"], r["usd"], r["attempts"]),
        )
        c.execute("UPDATE lines SET status = 'ready', ver = ?, error = NULL WHERE id = ?", (version, line_id))
    db.log_cost("generate", "modal", f"{r['gpu']} · {r['voice']} · v{version}", r["gpu_s"], r["usd"], line_id)


def submit(line_id: str):
    executor.submit(generate_line, line_id)

