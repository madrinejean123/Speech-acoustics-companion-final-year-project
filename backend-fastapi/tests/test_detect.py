import io
import wave

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _wav_bytes(duration_seconds: float = 0.3, sample_rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * int(sample_rate * duration_seconds))
    return buffer.getvalue()


def test_detect_returns_scores_for_every_type():
    response = client.post(
        "/detect", files={"audio": ("clip.wav", _wav_bytes(), "audio/wav")}
    )
    assert response.status_code == 200

    body = response.json()
    assert isinstance(body["flagged"], bool)
    for t in ["Block", "Prolongation", "SoundRep", "WordRep", "Interjection"]:
        assert 0.0 <= body["scores"][t] <= 1.0
    assert set(body["triggered_types"]).issubset(body["scores"].keys())
