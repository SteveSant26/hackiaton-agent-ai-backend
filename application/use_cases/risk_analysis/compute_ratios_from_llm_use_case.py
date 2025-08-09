from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis_response import RiskAnalysisOutput
from domain.interfaces import IFinancialRatioCalculator


class ComputeRatiosFromLLMUseCase(BaseUseCase[RiskAnalysisOutput, dict]):
    """Dado el output del LLM, intenta calcular ratios financieros básicos.

    Espera que RiskAnalysisOutput.datos_clave contenga llaves como:
    ventas, flujo_caja, activos, pasivos, etc., y mapea a nombres esperados por el
    calculador cuando sea posible.
    """

    def __init__(self, ratio_calculator: IFinancialRatioCalculator):
        super().__init__()
        self.ratio_calculator = ratio_calculator

    async def execute(self, analysis: RiskAnalysisOutput) -> dict:
        data = analysis.datos_clave or {}
        mapped = {
            "sales": data.get("ventas"),
            "total_assets": data.get("activos"),
            "total_liabilities": data.get("pasivos"),
            "current_assets": data.get("activos_corrientes"),
            "current_liabilities": data.get("pasivos_corrientes"),
            "net_income": data.get("utilidad_neta"),
            "equity": data.get("patrimonio"),
        }
        return self.ratio_calculator.compute_ratios(mapped)
