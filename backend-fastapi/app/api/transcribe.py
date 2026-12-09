from fastapi import APIRouter, File, UploadFile

from app.schemas.transcribe import TranscribeResponse

router = APIRouter(prefix="/transcribe", tags=["transcribe"])


@router.post("", response_model=TranscribeResponse)
async def transcribe(audio: UploadFile = File(...)) -> TranscribeResponse:
    """Stage 2 — verbatim transcript of one recorded utterance, kept
    character-exact up to and including the blocked fragment.

    Real model: facebook/mms-1b-all, loaded zero-shot from Hugging Face Hub
    (no custom weights to export — see DECISIONS.md). Wiring lands Day 3.
    """
    await audio.read()
    return TranscribeResponse(transcript="i wanted to go to the b b")
