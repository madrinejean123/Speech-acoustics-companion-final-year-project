from pydantic import BaseModel


class EnrollResponse(BaseModel):
    voice_id: str
