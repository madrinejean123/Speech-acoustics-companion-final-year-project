"""Shared fakes for the heavy, network-downloaded models (MMS-1b-all,
XTTS v2), wired in once via FastAPI's dependency_overrides so the whole
suite stays fast and offline. /detect and /predict use their real (small,
already-committed) checkpoints — no override needed for those.
"""
import numpy as np

from app.main import app
from app.models.audio import encode_wav_mono
from app.models.recognizer import get_recognizer
from app.models.voice_clone import get_voice_cloner


class FakeRecognizer:
    def transcribe(self, audio_bytes: bytes) -> str:
        return "i wanted to go to the b b"


class FakeVoiceCloner:
    def enroll(self, samples: list[bytes]) -> str:
        return "demo-voice"

    def synthesize(self, text: str, voice_id: str) -> bytes:
        if voice_id == "missing-voice":
            raise FileNotFoundError(voice_id)
        return encode_wav_mono(np.zeros(2_400, dtype=np.float32), 24_000)


app.dependency_overrides[get_recognizer] = FakeRecognizer
app.dependency_overrides[get_voice_cloner] = FakeVoiceCloner
