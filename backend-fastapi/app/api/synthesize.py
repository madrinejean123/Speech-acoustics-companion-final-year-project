from fastapi import APIRouter, Depends, HTTPException, Response

from app.models.voice_clone import VoiceCloner, get_voice_cloner
from app.schemas.synthesize import SynthesizeRequest

router = APIRouter(prefix="/synthesize", tags=["synthesize"])


@router.post("")
def synthesize(
    request: SynthesizeRequest, cloner: VoiceCloner = Depends(get_voice_cloner)
) -> Response:
    """Stage 4 (voice layer) — speak a predicted word in the user's own
    cloned voice. XTTS v2 inference from the voice_id's stored latents
    (see app/models/voice_clone.py)."""
    try:
        wav_bytes = cloner.synthesize(request.text, request.voice_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown voice_id: {request.voice_id}")
    return Response(content=wav_bytes, media_type="audio/wav")
