from __future__ import annotations
from application.use_cases.base_use_case import BaseUseCase
from domain.entities.credit_application import CreditApplicationEntity
from domain.enums import CreditApplicationStatus
from domain.repositories.credit_application_repository import (
    ICreditApplicationRepository,
)


class SubmitCreditApplicationUseCase(BaseUseCase[dict, dict]):
    def __init__(self, credit_repo: ICreditApplicationRepository):
        super().__init__()
        self.credit_repo = credit_repo

    async def execute(self, payload: dict) -> dict:
        tax_id = payload.get("tax_id")
        if not tax_id:
            raise ValueError("tax_id requerido")
        entity = CreditApplicationEntity(
            id=payload.get("id") or tax_id + "-app",  # simplificado
            tax_id=tax_id,
            social_handle=payload.get("social_handle"),
            submitted_files_ids=payload.get("file_ids", []),
            references_raw=payload.get("references", []),
            status=CreditApplicationStatus.SUBMITTED,
        )
        await self.credit_repo.create(entity)  # type: ignore[attr-defined]
        return {"application_id": entity.id, "status": entity.status}
