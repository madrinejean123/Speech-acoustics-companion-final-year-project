from pydantic import BaseModel, Field


class DetectResponse(BaseModel):
    flagged: bool
    scores: dict[str, float] = Field(
        ..., description="One score per disfluency type: Block, Prolongation, SoundRep, WordRep, Interjection."
    )
    triggered_types: list[str] = Field(
        ..., description="Types whose score passed their tuned decision threshold."
    )
