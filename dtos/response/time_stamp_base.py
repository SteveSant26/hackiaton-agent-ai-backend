import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_serializer


def _now_utc():  # helper for default_factory and tests
    return datetime.datetime.now(datetime.timezone.utc)


class TimeStampBase(BaseModel):
    # Aseguramos que siempre haya un valor y evitamos null en respuestas
    created_at: Optional[datetime.datetime] = Field(
        default_factory=_now_utc, description="Fecha de creación"
    )

    @field_serializer("created_at")
    def serialize_dt(
        self, v: datetime.datetime
    ):  # pragma: no cover - simple formatting
        if v is None:
            return None
        # ISO 8601 con timezone Z
        if v.tzinfo is None:
            v = v.replace(tzinfo=datetime.timezone.utc)
        return v.isoformat().replace("+00:00", "Z")
