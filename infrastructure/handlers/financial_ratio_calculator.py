from domain.interfaces import IFinancialRatioCalculator


class FinancialRatioCalculator(IFinancialRatioCalculator):
    def compute_ratios(self, data: dict) -> dict:
        ac = data.get("current_assets") or 0
        pc = data.get("current_liabilities") or 0
        at = data.get("total_assets") or 0
        pt = data.get("total_liabilities") or 0
        ventas = data.get("sales") or 0
        util_neta = data.get("net_income") or 0
        patrimonio = data.get("equity") or 0

        return {
            "current_ratio": (ac / pc) if pc else None,
            "debt_ratio": (pt / at) if at else None,
            "net_margin": (util_neta / ventas) if ventas else None,
            "roe": (util_neta / patrimonio) if patrimonio else None,
            "roa": (util_neta / at) if at else None,
        }
