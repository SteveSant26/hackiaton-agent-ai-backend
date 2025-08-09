from __future__ import annotations

import re
from typing import Any, Callable, List
from pydantic import BaseModel, Field, field_validator
from langchain.tools import StructuredTool
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase

RUC_PATTERN = re.compile(r"^\d{13}$")


class GetCompanyProfileInput(BaseModel):
    ruc: str = Field(..., description="RUC ecuatoriano de 13 dígitos")

    @field_validator("ruc")
    @classmethod
    def validate_ruc(cls, v: str) -> str:  # basic format check
        v = (v or "").strip()
        if not RUC_PATTERN.match(v):
            raise ValueError("Formato de RUC inválido, 13 dígitos requeridos")
        return v


def build_company_profile_tool(use_case: GetCompanyByRucUseCase) -> StructuredTool:
    async def _run(ruc: str) -> Any:  # adapter for tool call
        return (await use_case.execute(ruc)).model_dump()

    def sync_wrapper(ruc: str) -> Any:
        import asyncio
        return asyncio.run(_run(ruc))

    return StructuredTool.from_function(
        name="get_company_profile_by_ruc",
        description=(
            "Obtiene y persiste (upsert) el perfil empresarial oficial desde Supercias "
            "dado un RUC válido. Devuelve campos: business_name, estado legal, CIIU, tipo, "
            "fecha constitución, dirección, representante y metadatos."
        ),
        func=sync_wrapper,  # LangChain tools expect sync by default
        args_schema=GetCompanyProfileInput,
    )


__all__ = ["build_company_profile_tool", "GetCompanyProfileInput"]
