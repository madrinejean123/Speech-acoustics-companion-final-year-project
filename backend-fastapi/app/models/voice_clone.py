"""Stage 4 (voice layer) — XTTS v2 zero-shot voice cloning.

Only the computed speaker-latents (gpt_cond_latent, speaker_embedding) are
ever persisted, keyed by voice_id — never the raw enrollment recording,
matching the paper's ethics section (VIII-C).

Loaded lazily and cached, same reasoning as app/models/recognizer.py: XTTS
v2's checkpoint is a multi-GB download, so importing this module or
starting the app must never trigger it on its own.

NOT exercised locally: the `coqui-tts` package requires Python
>=3.10,<3.15 (https://coqui-tts.readthedocs.io), and this project's dev
machine runs 3.15 — install it in the Docker image (python:3.12-slim) or
a matching local venv to actually run this. Written against the
documented low-level API (readthedocs.io cloning.html / models/xtts.html):
`tts.get_conditioning_latents(audio_path=[...])` returns exactly
`(gpt_cond_latent, speaker_embedding)`, and the underlying model's
`inference(text, language, gpt_cond_latent, speaker_embedding)` returns a
dict with a `"wav"` key (24kHz waveform) — reached here via
`tts.synthesizer.tts_model`, the library's standard internal handle to
the raw model for advanced use.

The model is kept on CPU until a call actually needs the GPU: on a
Hugging Face ZeroGPU Space, GPU access only exists inside a function
decorated with `@gpu(...)` (see app/core/zerogpu.py), so `.to(device)`
happens there, not in __init__ — and latents are moved back to CPU
before being saved, so the .pt file is portable across devices/workers.
"""
import os
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path

import torch

from app.core.config import get_settings
from app.core.zerogpu import gpu
from app.models.audio import encode_wav_mono

LANGUAGE = "en"
SAMPLE_RATE = 24_000


class VoiceCloner:
    def __init__(self, model_id: str, voices_dir: Path):
        # Skip the interactive y/n prompt for the Coqui Public Model License.
        os.environ.setdefault("COQUI_TOS_AGREED", "1")
        from TTS.api import TTS

        self.tts = TTS(model_id)
        self.model = self.tts.synthesizer.tts_model
        self.voices_dir = voices_dir
        self.voices_dir.mkdir(parents=True, exist_ok=True)

    def enroll(self, samples: list[bytes]) -> str:
        voice_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, data in enumerate(samples):
                p = Path(tmp) / f"sample_{i}.wav"
                p.write_bytes(data)
                paths.append(str(p))
            gpt_cond_latent, speaker_embedding = _get_conditioning_latents(self, paths)
        torch.save(
            {
                "gpt_cond_latent": gpt_cond_latent.detach().cpu(),
                "speaker_embedding": speaker_embedding.detach().cpu(),
            },
            self.voices_dir / f"{voice_id}.pt",
        )
        return voice_id

    def synthesize(self, text: str, voice_id: str) -> bytes:
        voice_path = self.voices_dir / f"{voice_id}.pt"
        if not voice_path.exists():
            raise FileNotFoundError(f"unknown voice_id: {voice_id}")
        latents = torch.load(voice_path, map_location="cpu", weights_only=False)
        return _synthesize(
            self, text, latents["gpt_cond_latent"], latents["speaker_embedding"]
        )


@gpu(duration=180)
def _get_conditioning_latents(cloner: "VoiceCloner", paths: list[str]):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    cloner.tts.to(device)
    return cloner.tts.get_conditioning_latents(audio_path=paths)


@gpu(duration=180)
def _synthesize(cloner: "VoiceCloner", text: str, gpt_cond_latent, speaker_embedding):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    cloner.tts.to(device)
    out = cloner.model.inference(
        text, LANGUAGE, gpt_cond_latent.to(device), speaker_embedding.to(device)
    )
    return encode_wav_mono(out["wav"], SAMPLE_RATE)


@lru_cache
def _real_voice_cloner() -> VoiceCloner:
    settings = get_settings()
    return VoiceCloner(settings.tts_model_id, Path(settings.voices_dir))


def get_voice_cloner() -> VoiceCloner:
    """FastAPI dependency — override in tests to avoid the real model."""
    return _real_voice_cloner()
