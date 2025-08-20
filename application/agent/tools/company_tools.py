from __future__ import annotations

from typing import Any

from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from dtos.request.company.get_company_by_ruc_request import (
    GetCompanyByRucRequest as GetCompanyProfileInput,
)
from dtos.request.company.update_company_request import UpdateCompanyRequest

from langchain_core.tools import tool  # type: ignore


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


def build_update_company_tool(update_use_case: Any):  # UpdateCompanyByRucUseCase
    """Herramienta para actualizar información de empresa desde el chat.

    Entrada: { ruc: str, payload: UpdateCompanyRequest }
    """

    if tool is None:

        async def _fallback(ruc: str, payload: dict):  # type: ignore
            dto = await update_use_case.execute(ruc, payload)
            return dto.model_dump()

        _fallback.name = "update_company_info"  # type: ignore[attr-defined]
        return _fallback  # type: ignore

    class _Args(UpdateCompanyRequest):  # type: ignore[misc]
        ruc: str  # type: ignore[assignment]

    @tool("update_company_info", args_schema=_Args)  # type: ignore[arg-type]
    async def _update_company_info(ruc: str, **payload):  # type: ignore
        """Actualiza datos de una empresa por RUC con la nueva información proporcionada."""
        dto = await update_use_case.execute(ruc, payload)
        return dto.model_dump()

    return _update_company_info


COMPANY_PROFILE_TOOL_META = {
    "name": "get_company_profile_by_ruc",
    "purpose": "Recuperar perfil oficial de empresa por RUC",
    "input_schema": GetCompanyProfileInput.model_json_schema(),
}

__all__ = [
    "build_company_profile_tool",
    "GetCompanyProfileInput",
    "COMPANY_PROFILE_TOOL_META",
    "build_update_company_tool",
]
