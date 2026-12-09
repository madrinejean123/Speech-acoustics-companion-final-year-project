from fastapi import APIRouter, File, UploadFile

from app.schemas.detect import DetectResponse

router = APIRouter(prefix="/detect", tags=["detect"])


@router.post("", response_model=DetectResponse)
async def detect(audio: UploadFile = File(...)) -> DetectResponse:
    """Stage 1 — disfluency detection on one recorded utterance.

    Real model: app/models/weights/stage1_detector_pruned90.pt (2D-CNN,
    pruned 90%, see training/stage1_detector.py). Wiring lands when the
    inference module is built (Day 2) — this currently returns stub data
    so the client has a stable contract to build against.
    """
    await audio.read()  # consume the upload; real decode lands with the model
    return DetectResponse(
        flagged=True,
        scores={
            "Block": 0.83,
            "Prolongation": 0.05,
            "SoundRep": 0.03,
            "WordRep": 0.02,
            "Interjection": 0.04,
        },
        triggered_types=["Block"],
    )
