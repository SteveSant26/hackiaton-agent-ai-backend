from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class ScoringWeights:
    # Métricas financieras
    margin_weight: float = 0.35
    liquidity_weight: float = 0.2
    leverage_weight: float = 0.15

    # Señales alternativas
    digital_weight: float = 0.1
    sentiment_weight: float = 0.1
    refs_weight: float = 0.05
    payments_weight: float = 0.05


class RiskScoringService:
    def __init__(self, weights: Optional[ScoringWeights] = None):
        self.w = weights or ScoringWeights()

    def _normalize_ratio(self, value: float, low: float, high: float) -> float:
        if high == low:
            return 0.0
        x = (value - low) / (high - low)
        return max(0.0, min(1.0, x))

    def compute_score(
        self,
        *,
        monthly_revenue: float,
        monthly_expenses: float,
        cash_on_hand: float,
        assets: float,
        liabilities: float,
        digital_presence_score: Optional[float] = None,
        social_sentiment_score: Optional[float] = None,
        supplier_refs_score: Optional[float] = None,
        payment_history_score: Optional[float] = None,
    ) -> tuple[float, str, float, str]:
        # Métricas financieras básicas
        margin = (monthly_revenue - monthly_expenses) / monthly_revenue
        liquidity = cash_on_hand / max(1.0, monthly_expenses)
        leverage = liabilities / max(1.0, assets)

        # Normalizaciones heurísticas
        margin_n = self._normalize_ratio(margin, -0.2, 0.4)  # pérdidas a 40% margen
        liquidity_n = self._normalize_ratio(liquidity, 0.5, 6.0)  # meses de caja
        leverage_n = 1.0 - self._normalize_ratio(
            leverage, 0.0, 2.0
        )  # menos deuda mejor

        # Señales alternativas con fallback neutro 0.5
        digital_n = (
            digital_presence_score if digital_presence_score is not None else 0.5
        )
        sentiment_n = (
            social_sentiment_score if social_sentiment_score is not None else 0.5
        )
        refs_n = supplier_refs_score if supplier_refs_score is not None else 0.5
        pay_n = payment_history_score if payment_history_score is not None else 0.5

        # Score ponderado
        w = self.w
        score = (
            margin_n * w.margin_weight
            + liquidity_n * w.liquidity_weight
            + leverage_n * w.leverage_weight
            + digital_n * w.digital_weight
            + sentiment_n * w.sentiment_weight
            + refs_n * w.refs_weight
            + pay_n * w.payments_weight
        )

        # Nivel de riesgo
        if score >= 0.7:
            risk = "low"
        elif score >= 0.45:
            risk = "medium"
        else:
            risk = "high"

        # Límite de crédito heurístico
        credit_limit = max(0.0, monthly_revenue * score * 1.5)

        rationale = (
            f"margin={margin:.2f}, liquidity={liquidity:.2f}, leverage={leverage:.2f}; "
            f"alt_signals: digital={digital_n:.2f}, sentiment={sentiment_n:.2f}, refs={refs_n:.2f}, pay={pay_n:.2f}"
        )
        return score, risk, credit_limit, rationale

    def simulate(
        self,
        *,
        monthly_revenue: float,
        monthly_expenses: float,
        cash_on_hand: float,
        assets: float,
        liabilities: float,
        delta_revenue_pct: float = 0.0,
        delta_expenses_pct: float = 0.0,
        delta_sentiment: float = 0.0,
        digital_presence_score: Optional[float] = None,
        social_sentiment_score: Optional[float] = None,
        supplier_refs_score: Optional[float] = None,
        payment_history_score: Optional[float] = None,
    ) -> tuple[float, str, float, str]:
        # Aplicar variaciones
        new_revenue = monthly_revenue * (1.0 + delta_revenue_pct)
        new_expenses = monthly_expenses * (1.0 + delta_expenses_pct)
        new_sentiment = None
        if social_sentiment_score is not None:
            new_sentiment = max(0.0, min(1.0, social_sentiment_score + delta_sentiment))

        return self.compute_score(
            monthly_revenue=new_revenue,
            monthly_expenses=new_expenses,
            cash_on_hand=cash_on_hand,
            assets=assets,
            liabilities=liabilities,
            digital_presence_score=digital_presence_score,
            social_sentiment_score=(
                new_sentiment if new_sentiment is not None else social_sentiment_score
            ),
            supplier_refs_score=supplier_refs_score,
            payment_history_score=payment_history_score,
        )
