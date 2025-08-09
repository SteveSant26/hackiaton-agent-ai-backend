from typing import Optional

from pydantic import BaseModel


class RiskScoringRequestDTO(BaseModel):
    """Datos de entrada para calcular el riesgo financiero de una PYME."""

    text: str