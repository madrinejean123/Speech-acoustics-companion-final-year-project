from fastapi import APIRouter

from app.models.predictor import Predictor, get_predictor
from app.schemas.predict import Guess, PredictRequest, PredictResponse

router = APIRouter(prefix="/predict", tags=["predict"])


@router.post("", response_model=PredictResponse)
def predict(request: PredictRequest) -> PredictResponse:
    """Stage 3 — blocked-word prediction on the verbatim partial transcript.

    Char-LSTM (dynamic INT8) + beam search, ported from the Stage 3
    notebook's topk_words(). speak_directly follows the calibrated
    speak_at threshold in stage3_manifest.json.
    """
    predictor: Predictor = get_predictor()
    guesses, speak_directly = predictor.predict(request.text)
    return PredictResponse(
        guesses=[Guess(text=w, confidence=p) for w, p in guesses],
        speak_directly=speak_directly,
    )
