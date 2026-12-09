import io
import wave

from fastapi.testclient import TestClient

from app.main import app
from app.models.recognizer import get_recognizer


class _FakeRecognizer:
    def transcribe(self, audio_bytes: bytes) -> str:
        return "i wanted to go to the b b"


app.dependency_overrides[get_recognizer] = _FakeRecognizer

client = TestClient(app)


def _wav_bytes(duration_seconds: float = 0.3, sample_rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * int(sample_rate * duration_seconds))
    return buffer.getvalue()


def test_transcribe_returns_a_transcript():
    response = client.post(
        "/transcribe", files={"audio": ("clip.wav", _wav_bytes(), "audio/wav")}
    )
    assert response.status_code == 200
    assert isinstance(response.json()["transcript"], str)
