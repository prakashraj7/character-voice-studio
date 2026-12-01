"""Chatterbox TTS on Modal: the GPU half of Character Voice Studio.

Test one line (writes an MP3 on your Mac):
    modal run modal_app/voice_app.py --text "Nothing ever happens up here." --emotion bored

Deploy so the FastAPI backend can call it:
    modal deploy modal_app/voice_app.py

Then, from Python:
    Voice = modal.Cls.from_name("character-voice-studio", "Chatterbox")
    result = Voice().generate.remote(text="...", emotion="panicked", reference_audio=wav_bytes)
"""

import time
from pathlib import Path

import modal

APP_NAME = "character-voice-studio"
CACHE_DIR = "/cache"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg")
    .pip_install("chatterbox-tts==0.1.7")
    .env({"HF_HOME": CACHE_DIR})
)

# Model weights are downloaded once and kept here, so later cold starts are fast.
cache = modal.Volume.from_name("chatterbox-cache", create_if_missing=True)

app = modal.App(APP_NAME, image=image)

# Chatterbox has no text "style" instruction. Emotion comes from two knobs:
#   exaggeration: how expressive (0.25 flat .. 1.0+ very intense)
#   cfg_weight:   lower = faster, looser pacing; higher = slower, more careful
# Tune these by ear; they are the main lever for "does the emotion land".
EMOTION_SETTINGS = {
    "neutral":      {"exaggeration": 0.50, "cfg_weight": 0.50},
    "bored":        {"exaggeration": 0.30, "cfg_weight": 0.60},
    "soothing":     {"exaggeration": 0.35, "cfg_weight": 0.60},
    "sad":          {"exaggeration": 0.40, "cfg_weight": 0.60},
    "disappointed": {"exaggeration": 0.45, "cfg_weight": 0.55},
    "curious":      {"exaggeration": 0.55, "cfg_weight": 0.50},
    "sarcastic":    {"exaggeration": 0.55, "cfg_weight": 0.50},
    "happy":        {"exaggeration": 0.65, "cfg_weight": 0.45},
    "playful":      {"exaggeration": 0.65, "cfg_weight": 0.45},
    "frustrated":   {"exaggeration": 0.65, "cfg_weight": 0.40},
    "excited":      {"exaggeration": 0.75, "cfg_weight": 0.40},
    "surprised":    {"exaggeration": 0.75, "cfg_weight": 0.40},
    "angry":        {"exaggeration": 0.75, "cfg_weight": 0.35},
    "afraid":       {"exaggeration": 0.85, "cfg_weight": 0.30},
    "panicked":     {"exaggeration": 0.95, "cfg_weight": 0.30},
    # High intensity with slow, careful pacing: big pitch jumps and dramatic pauses.
    "dramatic":     {"exaggeration": 1.75, "cfg_weight": 0.85},
}


@app.cls(
    gpu=["L4", "A10G"],  # first one that's free; both fit Chatterbox easily
    volumes={CACHE_DIR: cache},
    scaledown_window=300,  # keep the GPU warm 5 min after the last line, then stop paying
    timeout=600,
)
class Chatterbox:
    @modal.enter()
    def load(self):
        from chatterbox.tts import ChatterboxTTS

        t = time.time()
        self.model = ChatterboxTTS.from_pretrained(device="cuda")
        # Built-in voice, restored whenever a call has no reference clip.
        self.default_conds = self.model.conds
        cache.commit()
        print(f"Chatterbox loaded in {time.time() - t:.1f}s")

    @modal.method()
    def generate(
        self,
        text: str,
        emotion: str = "neutral",
        reference_audio: bytes | None = None,
        exaggeration: float | None = None,
        cfg_weight: float | None = None,
        temperature: float = 0.8,
    ) -> dict:
        """Speak one line. Returns MP3 bytes plus timing for cost logging."""
        import subprocess
        import tempfile

        import torchaudio

        settings = dict(EMOTION_SETTINGS.get(emotion, EMOTION_SETTINGS["neutral"]))
        if exaggeration is not None:
            settings["exaggeration"] = exaggeration
        if cfg_weight is not None:
            settings["cfg_weight"] = cfg_weight

        import torch

        t = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            prompt_path = None
            if reference_audio:
                # Normalise any upload (mp3, m4a, browser webm/ogg) to 24 kHz mono WAV.
                raw = f"{tmp}/reference_raw"
                Path(raw).write_bytes(reference_audio)
                prompt_path = f"{tmp}/reference.wav"
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ac", "1", "-ar", "24000", prompt_path],
                    check=True,
                )
            else:
                self.model.conds = self.default_conds

            wav = self.model.generate(
                text,
                audio_prompt_path=prompt_path,
                temperature=temperature,
                **settings,
            )
            gen_seconds = time.time() - t

            wav_path, mp3_path = f"{tmp}/out.wav", f"{tmp}/out.mp3"
            torchaudio.save(wav_path, wav.cpu(), self.model.sr)
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-ac", "1", "-b:a", "128k", mp3_path],
                check=True,
            )
            mp3 = Path(mp3_path).read_bytes()

        return {
            "mp3": mp3,
            "duration_s": round(wav.shape[-1] / self.model.sr, 2),
            "gen_s": round(gen_seconds, 2),
            "gpu_s": round(time.time() - t, 2),  # whole call on the GPU, for cost logging
            "gpu": torch.cuda.get_device_name(0),
            "settings": settings,
        }


@app.local_entrypoint()
def main(
    text: str = "Nothing ever happens up here.",
    emotion: str = "bored",
    ref: str = "",
    out: str = "test.mp3",
):
    """Generate one line and save it locally. --ref is an optional voice sample (wav/mp3)."""
    reference = Path(ref).read_bytes() if ref else None
    t = time.time()
    result = Chatterbox().generate.remote(text=text, emotion=emotion, reference_audio=reference)
    Path(out).write_bytes(result["mp3"])
    print(
        f"Saved {out}: {result['duration_s']}s of audio, "
        f"GPU generation {result['gen_s']}s, round trip {time.time() - t:.1f}s, settings {result['settings']}"
    )
