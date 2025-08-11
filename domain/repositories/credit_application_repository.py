from __future__ import annotations

from abc import abstractmethod

from domain.entities.credit_application import CreditApplicationEntity
from .base_repository import IBaseRepository


class ICreditApplicationRepository(IBaseRepository[CreditApplicationEntity, object, object]):
    @abstractmethod
    async def get_by_tax_id(self, tax_id: str) -> list[CreditApplicationEntity]: ...

    @abstractmethod
    async def update_status(self, application_id: str, status: str) -> None: ...
