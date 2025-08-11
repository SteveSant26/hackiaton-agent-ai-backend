from __future__ import annotations
from beanie import Indexed
from pydantic import Field
from .time_stamp_mixin import TimeStampMixin
from domain.enums import CreditApplicationStatus

class CreditApplicationDocument(TimeStampMixin):
    tax_id: str = Indexed()
    status: CreditApplicationStatus = Field(default=CreditApplicationStatus.SUBMITTED)
    submitted_files_ids: list[str] = Field(default_factory=list)
    social_handle: str | None = None
    references_raw: list[dict] = Field(default_factory=list)
    notes: str | None = None

    class Settings:
        name = "credit_applications"
