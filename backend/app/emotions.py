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


def settings_for(norm: str, delivery: str = "") -> dict:
    s = dict(EMOTION_SETTINGS.get(norm, EMOTION_SETTINGS["neutral"]))
    d = (delivery or "").lower()
    if any(w in d for w in LOUDER):
        s["exaggeration"] += 0.1
        s["cfg_weight"] -= 0.05
    if any(w in d for w in QUIETER):
        s["exaggeration"] -= 0.1
        s["cfg_weight"] += 0.05
    s["exaggeration"] = round(min(1.2, max(0.25, s["exaggeration"])), 2)
    s["cfg_weight"] = round(min(0.8, max(0.2, s["cfg_weight"])), 2)
    return s


def emotion_names() -> list[str]:
    return list(EMOTION_SETTINGS)
