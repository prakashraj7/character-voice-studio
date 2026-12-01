"""Planner emotion labels -> normalized emotion -> Chatterbox settings."""

from modal_app.voice_app import EMOTION_SETTINGS  # single source of truth, shared with Modal

PLANNER_MAP = {
    "bored": "bored",
    "playful": "playful",
    "alarm": "afraid",
    "delight vs. annoyance": "happy",
    "disappointment": "disappointed",
    "doubt": "frustrated",
    "anger": "angry",
    "panic, desperation": "panicked",
    "disbelief": "frustrated",
    "fear": "afraid",
    "regret, comfort": "soothing",
}

# Chatterbox can't read a delivery note, so a few words in it nudge intensity and pace.
LOUDER = ("loud", "shout", "scream", "urgent", "desperate", "cracking", "breaking", "breathless", "over-acted")
QUIETER = ("soft", "quiet", "gentle", "mutter", "flat", "tired", "sigh", "cold")


def normalize(label: str, fallback: str = "neutral") -> str:
    k = (label or "").strip().lower()
    if k in PLANNER_MAP:
        return PLANNER_MAP[k]
    return k if k in EMOTION_SETTINGS else fallback


# Same ranges as the Chatterbox demo.
EXAG_RANGE = (0.25, 2.0)
CFG_RANGE = (0.2, 1.0)


def clamp(v: float, lo_hi: tuple[float, float]) -> float:
    return round(min(lo_hi[1], max(lo_hi[0], float(v))), 2)


def settings_for(norm: str, delivery: str = "", ex: float | None = None, cfg: float | None = None) -> dict:
    """Emotion preset, nudged by the delivery note. Fine-tune values (ex, cfg) replace both when set."""
    s = dict(EMOTION_SETTINGS.get(norm, EMOTION_SETTINGS["neutral"]))
    d = (delivery or "").lower()
    if any(w in d for w in LOUDER):
        s["exaggeration"] += 0.1
        s["cfg_weight"] -= 0.05
    if any(w in d for w in QUIETER):
        s["exaggeration"] -= 0.1
        s["cfg_weight"] += 0.05
    if ex is not None:
        s["exaggeration"] = ex
    if cfg is not None:
        s["cfg_weight"] = cfg
    s["exaggeration"] = clamp(s["exaggeration"], EXAG_RANGE)
    s["cfg_weight"] = clamp(s["cfg_weight"], CFG_RANGE)
    return s


def emotion_names() -> list[str]:
    return list(EMOTION_SETTINGS)
