from __future__ import annotations

from typing import Any

from langchain.tools import StructuredTool

from application.use_cases.company.get_company_by_ruc import \
    GetCompanyByRucUseCase
from dtos.request.company.get_company_by_ruc_request import \
    GetCompanyByRucRequest as GetCompanyProfileInput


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
        func=sync_wrapper,
        args_schema=GetCompanyProfileInput,
    )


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
