import uuid

from fastapi import APIRouter, File, UploadFile

from app.schemas.enroll import EnrollResponse

router = APIRouter(prefix="/enroll", tags=["enroll"])


@router.post("", response_model=EnrollResponse)
async def enroll(samples: list[UploadFile] = File(...)) -> EnrollResponse:
    """Stage 4 (voice layer) — register a user's voice from a few seconds of
    them reading sentences aloud, at app onboarding.

    Real model: XTTS v2 speaker-latent extraction. Only the computed latents
    are stored server-side, keyed by voice_id — never the raw recording
    (see the paper's ethics section, VIII-C). Wiring lands Day 3/4.
    """
    for s in samples:
        await s.read()
    return EnrollResponse(voice_id=str(uuid.uuid4()))
