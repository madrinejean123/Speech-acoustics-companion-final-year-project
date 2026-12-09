"""Stage 2 — ASR: facebook/mms-1b-all, zero-shot (no fine-tuning), greedy
CTC decode. See DECISIONS.md for why no custom weights are exported here.

Loaded lazily and cached, so importing this module (and starting the app,
or running the test suite against the stub via dependency override) never
triggers the ~2-4GB model download on its own.
"""
from functools import lru_cache

import torch

from app.core.config import get_settings
from app.models.audio import load_waveform_16k


class Recognizer:
    def __init__(self, model_id: str):
        from transformers import AutoProcessor, Wav2Vec2ForCTC

        # English ("eng") is MMS-1b-all's default adapter, so no target_lang
        # kwarg is needed for this project's English-only use case.
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = Wav2Vec2ForCTC.from_pretrained(model_id)
        self.model.eval()

    @torch.no_grad()
    def transcribe(self, audio_bytes: bytes) -> str:
        waveform = load_waveform_16k(audio_bytes)
        inputs = self.processor(
            waveform, sampling_rate=16_000, return_tensors="pt"
        )
        logits = self.model(**inputs).logits
        ids = torch.argmax(logits, dim=-1)
        return self.processor.batch_decode(ids)[0].strip().lower()


@lru_cache
def _real_recognizer() -> Recognizer:
    settings = get_settings()
    return Recognizer(settings.asr_model_id)


def get_recognizer() -> Recognizer:
    """FastAPI dependency — override in tests to avoid the real model."""
    return _real_recognizer()
