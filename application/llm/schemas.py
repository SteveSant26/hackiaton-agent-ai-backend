from pydantic import BaseModel, Field
from typing import Literal


class RiskAnalysisOutput(BaseModel):
    resumen: str = Field(..., description="Resumen del documento")
    datos_clave: dict = Field(
        ...,
        description="Datos financieros normalizados: ventas, flujo_caja, activos, pasivos",
    )
    riesgo: Literal["alto", "medio", "bajo"]
    justificacion: str

    @classmethod
    def empty(cls) -> "RiskAnalysisOutput":
        return cls(
            resumen=NO_DATA,
            datos_clave={
                "ventas": NO_DATA,
                "flujo_caja": NO_DATA,
                "activos": NO_DATA,
                "pasivos": NO_DATA,
            },
            riesgo="medio",
            justificacion=NO_DATA,
        )


# Constante compartida para datos no presentes
NO_DATA: str = "No disponible"
