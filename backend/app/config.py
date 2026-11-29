"""Settings, paths and prices. Secrets come from backend/.env, never from code."""

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

# Local runs use backend/storage; the live Modal app points this at a persistent Volume.
STORAGE = Path(os.getenv("STORAGE_DIR", str(BACKEND_DIR / "storage")))
AUDIO_DIR = STORAGE / "audio"
VOICE_DIR = STORAGE / "voices"
PREVIEW_DIR = STORAGE / "previews"
UPLOAD_DIR = STORAGE / "uploads"
DB_PATH = STORAGE / "studio.db"
PRESET_DIR = BACKEND_DIR / "samples" / "voices" / "presets"  # kid.wav, eld.wav, smi.wav, nar.wav
SAMPLE_PLANNER = Path(__file__).resolve().parent / "sample_planner.json"

for d in (AUDIO_DIR, VOICE_DIR, PREVIEW_DIR, UPLOAD_DIR, PRESET_DIR):
    d.mkdir(parents=True, exist_ok=True)

MODAL_APP = os.getenv("MODAL_APP", "character-voice-studio")
MODAL_CLASS = os.getenv("MODAL_CLASS", "Chatterbox")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Hackathon rule: automatic retries are capped; failures go to a person.
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "1"))
# Lines generated in parallel on Modal.
MAX_PARALLEL = int(os.getenv("MAX_PARALLEL", "3"))

# Guards for a public link: a hard cap on total logged GPU spend, and GPU calls per visitor per 10 minutes.
BUDGET_USD = float(os.getenv("BUDGET_USD", "3"))
RATE_LIMIT_CALLS = int(os.getenv("RATE_LIMIT_CALLS", "40"))

# Built React UI. When set (the live app), FastAPI serves it at "/".
FRONTEND_DIST = os.getenv("FRONTEND_DIST", "")

# Modal GPU price in USD per second. Estimates: check https://modal.com/pricing and update.
# Keys are matched against torch's device name: an A10G reports itself as "NVIDIA A10".
GPU_USD_PER_SECOND = {
    "L4": float(os.getenv("PRICE_L4", "0.000222")),
    "A10": float(os.getenv("PRICE_A10G", "0.000306")),
}
GPU_USD_FALLBACK = max(GPU_USD_PER_SECOND.values())


def gpu_price(device_name: str) -> float:
    for key, price in GPU_USD_PER_SECOND.items():
        if key.lower() in (device_name or "").lower():
            return price
    return GPU_USD_FALLBACK
