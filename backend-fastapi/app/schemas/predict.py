from pydantic import BaseModel, Field


class PredictRequest(BaseModel):
    text: str


class Guess(BaseModel):
    text: str
    confidence: float = Field(..., ge=0.0, le=1.0)


class PredictResponse(BaseModel):
    guesses: list[Guess]
    speak_directly: bool = Field(
        False,
        description=(
            "True when the top guess's confidence passed the stage's calibrated "
            "speak-aloud threshold (speak_at in stage3_manifest.json). When False, "
            "the app must show the candidates and let the user choose."
        ),
    )
