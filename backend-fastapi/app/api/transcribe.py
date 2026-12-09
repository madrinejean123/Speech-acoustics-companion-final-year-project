from fastapi import APIRouter, Depends, File, UploadFile

from app.models.recognizer import Recognizer, get_recognizer
from app.schemas.transcribe import TranscribeResponse

router = APIRouter(prefix="/transcribe", tags=["transcribe"])


@router.post("", response_model=TranscribeResponse)
async def transcribe(
    audio: UploadFile = File(...), recognizer: Recognizer = Depends(get_recognizer)
) -> TranscribeResponse:
    """Stage 2 — verbatim transcript of one recorded utterance.

    facebook/mms-1b-all, loaded zero-shot (no fine-tuning, no custom
    weights — see DECISIONS.md), greedy CTC decode.
    """
    data = await audio.read()
    transcript = recognizer.transcribe(data)
    return TranscribeResponse(transcript=transcript)
