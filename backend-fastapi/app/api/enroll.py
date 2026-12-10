from fastapi import APIRouter, Depends, File, UploadFile

from app.models.voice_clone import VoiceCloner, get_voice_cloner
from app.schemas.enroll import EnrollResponse

router = APIRouter(prefix="/enroll", tags=["enroll"])


@router.post("", response_model=EnrollResponse)
async def enroll(
    samples: list[UploadFile] = File(...),
    cloner: VoiceCloner = Depends(get_voice_cloner),
) -> EnrollResponse:
    """Stage 4 (voice layer) — register a user's voice from a few seconds of
    them reading sentences aloud, at app onboarding.

    XTTS v2 speaker-latent extraction. Only the computed latents are stored
    server-side, keyed by voice_id — never the raw recording (see the
    paper's ethics section, VIII-C).
    """
    data = [await s.read() for s in samples]
    voice_id = cloner.enroll(data)
    return EnrollResponse(voice_id=voice_id)
