"""Stage 2 — ASR: facebook/mms-1b-all, zero-shot (no fine-tuning), greedy
CTC decode. See DECISIONS.md for why no custom weights are exported here.

Loaded lazily and cached, so importing this module (and starting the app,
or running the test suite against the stub via dependency override) never
triggers the ~2-4GB model download on its own.

On a Hugging Face ZeroGPU Space, a @gpu(...)-decorated call actually runs
in a separate worker process, reached by pickling its arguments (not a
plain in-process call) — so the loaded model (an nn.Module using
weight-normalised, "parametrized" conv layers) can never be passed as an
argument: PyTorch refuses to pickle those directly. Instead only plain
data (model_id, audio bytes) crosses that boundary, and _load() — cached
per worker process — holds the real model as a module-level object the
decorated function reaches via closure.
"""
from functools import lru_cache

import torch

from app.core.config import get_settings
from app.core.zerogpu import gpu
from app.models.audio import load_waveform_16k


@lru_cache
def _load(model_id: str):
    from transformers import AutoProcessor, Wav2Vec2ForCTC

    # English ("eng") is MMS-1b-all's default adapter, so no target_lang
    # kwarg is needed for this project's English-only use case.
    processor = AutoProcessor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id)
    model.eval()
    return processor, model


class Recognizer:
    def __init__(self, model_id: str):
        self.model_id = model_id
        _load(model_id)  # warm the cache now, not on the first request

    def transcribe(self, audio_bytes: bytes) -> str:
        return _transcribe(self.model_id, audio_bytes)


@gpu(duration=120)
@torch.no_grad()
def _transcribe(model_id: str, audio_bytes: bytes) -> str:
    processor, model = _load(model_id)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    waveform = load_waveform_16k(audio_bytes)
    inputs = processor(waveform, sampling_rate=16_000, return_tensors="pt")
    inputs = {k: v.to(device) for k, v in inputs.items()}
    logits = model(**inputs).logits
    ids = torch.argmax(logits, dim=-1)
    return processor.batch_decode(ids)[0].strip().lower()


@lru_cache
def _real_recognizer() -> Recognizer:
    settings = get_settings()
    return Recognizer(settings.asr_model_id)


def get_recognizer() -> Recognizer:
    """FastAPI dependency — override in tests to avoid the real model."""
    return _real_recognizer()
