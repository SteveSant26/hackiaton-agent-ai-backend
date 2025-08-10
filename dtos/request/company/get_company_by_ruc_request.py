"""DTO de entrada para obtener perfil de compañía por RUC.

Centraliza la validación del RUC para reutilizarse entre capa HTTP, agentes y casos de uso.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

RUC_PATTERN = re.compile(r"^\d{13}$")


class GetCompanyByRucRequest(BaseModel):
    ruc: str = Field(..., description="RUC ecuatoriano de 13 dígitos")

    @field_validator("ruc")
    @classmethod
    def validate_ruc(cls, v: str) -> str:  # noqa: D401 - simple validation
        v = (v or "").strip()
        if not RUC_PATTERN.match(v):
            raise ValueError("Formato de RUC inválido, 13 dígitos requeridos")
        return v


__all__ = ["GetCompanyByRucRequest", "RUC_PATTERN"]
