from fastapi import APIRouter, File, UploadFile

from app.models.detector import Detector, get_detector
from app.schemas.detect import DetectResponse

router = APIRouter(prefix="/detect", tags=["detect"])


@router.post("", response_model=DetectResponse)
async def detect(audio: UploadFile = File(...)) -> DetectResponse:
    """Stage 1 — disfluency detection on one recorded utterance.

    CNN2D (pruned 90%) forward pass on a 40-band log-mel spectrogram of the
    uploaded WAV. See training/stage1_detector.py for how the checkpoint
    was produced.
    """
    data = await audio.read()
    detector: Detector = get_detector()
    flagged, scores, triggered_types = detector.detect(data)
    return DetectResponse(flagged=flagged, scores=scores, triggered_types=triggered_types)
