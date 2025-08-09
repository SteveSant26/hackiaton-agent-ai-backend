from pydantic import BaseModel


class SourceEvidence(BaseModel):
    chunk_index: int
    evidence: str
