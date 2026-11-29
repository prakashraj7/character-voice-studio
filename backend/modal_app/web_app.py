"""The live app on Modal: the React UI and the FastAPI backend on one small CPU container.

Build the UI, then deploy (Chatterbox must already be deployed from voice_app.py):
    cd character-voice-studio && npm run build
    cd ../backend && .venv/bin/modal deploy modal_app/web_app.py

The database and generated MP3s live on the "voice-studio-data" Volume, so they survive restarts.
"""

import threading
import time
from pathlib import Path

import modal

BACKEND = Path(__file__).resolve().parent.parent
DIST = BACKEND.parent / "character-voice-studio" / "dist"
DATA_DIR = "/data"

data = modal.Volume.from_name("voice-studio-data", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("fastapi==0.115.6", "python-multipart==0.0.20", "python-dotenv==1.0.1", "modal==1.6.4")
    .env({
        "STORAGE_DIR": DATA_DIR,
        "FRONTEND_DIST": "/frontend",
        "BUDGET_USD": "3",       # hard cap on logged GPU spend for the public demo
        "RATE_LIMIT_CALLS": "40",  # GPU calls per visitor per 10 minutes
    })
    .add_local_dir(BACKEND / "app", "/root/app", ignore=["__pycache__"])
    .add_local_dir(BACKEND / "modal_app", "/root/modal_app", ignore=["__pycache__"])
    .add_local_dir(BACKEND / "samples" / "voices", "/root/samples/voices")
    .add_local_dir(DIST, "/frontend")
)

app = modal.App("character-voice-studio-web", image=image)


@app.cls(
    volumes={DATA_DIR: data},
    cpu=0.5,
    memory=1024,
    max_containers=1,        # one SQLite writer
    scaledown_window=900,    # stay up 15 minutes after the last visit
    timeout=600,
)
@modal.concurrent(max_inputs=50)
class Web:
    @modal.enter()
    def start(self):
        # Save the database and audio to the Volume every 15 seconds.
        def loop():
            while True:
                time.sleep(15)
                try:
                    data.commit()
                except Exception as e:  # noqa: BLE001
                    print("volume commit failed:", e)

        threading.Thread(target=loop, daemon=True).start()

    @modal.exit()
    def stop(self):
        data.commit()

    @modal.asgi_app()
    def ui(self):
        from app.db import is_loaded, load_sample
        from app.main import app as api

        if not is_loaded():
            load_sample()
        return api
