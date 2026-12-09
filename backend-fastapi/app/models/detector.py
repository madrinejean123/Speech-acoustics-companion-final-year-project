"""Stage 1 — disfluency detection: CNN2D forward pass on one uploaded WAV."""
from functools import lru_cache
from pathlib import Path

import torch

from app.core.config import get_settings
from app.models.architectures import CNN2D
from app.models.audio import wav_bytes_to_logmel


class Detector:
    def __init__(self, checkpoint_path: Path):
        ckpt = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        self.model = CNN2D()
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.classes = ckpt["classes"]
        self.mu = float(ckpt["norm"]["mu"])
        self.sd = float(ckpt["norm"]["sd"])
        self.thresholds = ckpt["thresholds"]

    @torch.no_grad()
    def detect(self, audio_bytes: bytes) -> tuple[bool, dict[str, float], list[str]]:
        mel = wav_bytes_to_logmel(audio_bytes)
        x = torch.from_numpy((mel - self.mu) / self.sd).unsqueeze(0)
        probs = torch.sigmoid(self.model(x))[0].tolist()

        scores = dict(zip(self.classes, probs))
        triggered = [
            c for c, p, thr in zip(self.classes, probs, self.thresholds) if p >= thr
        ]
        return bool(triggered), scores, triggered


@lru_cache
def get_detector() -> Detector:
    settings = get_settings()
    path = Path(settings.model_dir) / "stage1_detector_pruned90.pt"
    return Detector(path)
