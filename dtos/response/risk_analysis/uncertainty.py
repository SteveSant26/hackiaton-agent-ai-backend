from pydantic import BaseModel


class Uncertainty(BaseModel):
    has_low_context: bool
    notes: str
