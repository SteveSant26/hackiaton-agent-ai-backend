from __future__ import annotations

from typing import Any

from langchain.tools import StructuredTool
from pydantic import BaseModel
import json

from application.use_cases.company.get_company_by_ruc import \
    GetCompanyByRucUseCase
from dtos.request.company.get_company_by_ruc_request import \
    GetCompanyByRucRequest as GetCompanyProfileInput


def build_company_profile_tool(use_case: GetCompanyByRucUseCase) -> StructuredTool:
    async def _run(ruc: str) -> Any:  # adapter for tool call (async directamente)
        dto = await use_case.execute(ruc)
        return dto.model_dump()

    # LangChain detecta coroutine automáticamente si la función es async
    tool = StructuredTool.from_function(
        name="get_company_profile_by_ruc",
        description=(
            "Obtiene y persiste (upsert) el perfil empresarial oficial desde Supercias "
            "dado un RUC válido. Devuelve campos: business_name, estado legal, CIIU, tipo, "
            "fecha constitución, dirección, representante y metadatos."
        ),
        func=_run,
        args_schema=GetCompanyProfileInput,
    )
    # Garantizamos atributo ainvoke si LangChain no lo añade (retrocompat)
    if not hasattr(tool, "ainvoke"):
        async def _ainvoke_wrapped(args):
            return await _run(**args)
        tool.ainvoke = _ainvoke_wrapped  # type: ignore[attr-defined]
    return tool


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
