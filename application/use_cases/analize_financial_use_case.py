import re
from typing import Dict

from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces import IFinancialRatioCalculator, IPDFHandler


class AnalyzeFinancialUseCase(BaseUseCase[str, dict]):
    def __init__(
        self, pdf_handler: IPDFHandler, ratio_calculator: IFinancialRatioCalculator
    ):
        self.pdf_handler = pdf_handler
        self.ratio_calculator = ratio_calculator

    async def execute(self, url: str) -> Dict:
        pdf_bytes = self.pdf_handler.download_file(url)
        text = self.pdf_handler.pdf_to_text(pdf_bytes)

        data = self.parse_data_from_text(text)
        ratios = self.ratio_calculator.compute_ratios(data)
        return ratios

    def parse_data_from_text(self, text: str) -> dict:
        def extract_value(label):
            match = re.search(rf"{label}[:\s]+([\d,\.]+)", text, re.IGNORECASE)
            if match:
                return float(match.group(1).replace(",", ""))
            return 0.0

        return {
            "current_assets": extract_value("activos? corrientes?"),
            "current_liabilities": extract_value("pasivos? corrientes?"),
            "total_assets": extract_value("activo total"),
            "total_liabilities": extract_value("pasivo total"),
            "sales": extract_value("ventas"),
            "net_income": extract_value("utilidad neta"),
            "equity": extract_value("patrimonio"),
        }
