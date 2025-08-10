from __future__ import annotations

from typing import Any

from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from dtos.request.company.get_company_by_ruc_request import (
    GetCompanyByRucRequest as GetCompanyProfileInput,
)

try:  # LangChain core tool decorator
    from langchain_core.tools import tool  # type: ignore
except Exception:  # pragma: no cover
    tool = None  # type: ignore


def build_company_profile_tool(use_case: GetCompanyByRucUseCase):
    """Devuelve herramienta LangChain (function/tool) compatible con bind_tools.

    Usa decorador @tool para que sea convertible a OpenAI function automáticamente.
    """

    if tool is None:  # fallback mínimo si langchain_core.tools no disponible

        async def _fallback(ruc: str):  # type: ignore
            dto = await use_case.execute(ruc)
            return dto.model_dump()

        _fallback.name = "get_company_profile_by_ruc"  # type: ignore[attr-defined]
        _fallback.args_schema = GetCompanyProfileInput  # type: ignore[attr-defined]
        return _fallback  # type: ignore

    @tool("get_company_profile_by_ruc", args_schema=GetCompanyProfileInput)
    async def _get_company_profile_by_ruc(ruc: str):  # type: ignore
        """Obtiene y persiste (upsert) perfil de empresa (fuentes Supercias + SRI)."""
        dto = await use_case.execute(ruc)
        return dto.model_dump()

    return _get_company_profile_by_ruc


COMPANY_PROFILE_TOOL_META = {
    "name": "get_company_profile_by_ruc",
    "purpose": "Recuperar perfil oficial de empresa por RUC",
    "input_schema": GetCompanyProfileInput.model_json_schema(),
}

__all__ = [
    "build_company_profile_tool",
    "GetCompanyProfileInput",
    "COMPANY_PROFILE_TOOL_META",
]
