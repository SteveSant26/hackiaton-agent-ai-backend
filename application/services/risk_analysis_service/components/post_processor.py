from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from dtos.response.risk_analysis import NO_DATA

logger = logging.getLogger(__name__)


class NumericAugmentor:
    NUMBER_PATTERN = re.compile(
        r"(?P<prefix>ventas|sales|ingresos|revenue|activos|assets|pasivos|liabilities|cash flow|flujo de caja)[^\d]{0,20}(?P<value>[\$€]?\s?[-+]?\d+[\d.,]*)",
        re.IGNORECASE,
    )

    def extract_numbers(self, text: str) -> Dict[str, float]:
        res: Dict[str, float] = {}
        for m in self.NUMBER_PATTERN.finditer(text):
            key_raw = m.group("prefix").lower()
            value_raw = m.group("value")
            cleaned = (
                value_raw.replace("$", "").replace("€", "").replace(",", "").strip()
            )
            try:
                val = float(re.findall(r"[-+]?\d*\.?\d+", cleaned)[0])
            except Exception:
                continue
            if any(k in key_raw for k in ["venta", "sale", "ingreso", "revenue"]):
                res.setdefault("sales", val)
            elif any(k in key_raw for k in ["cash", "flujo"]):
                res.setdefault("cash_flow", val)
            elif any(k in key_raw for k in ["activo", "asset"]):
                res.setdefault("assets", val)
            elif any(k in key_raw for k in ["pasivo", "liabil"]):
                res.setdefault("liabilities", val)
        return res

    def compute_ratios(self, numbers: Dict[str, float]) -> Dict[str, float]:
        ratios: Dict[str, float] = {}
        a = numbers.get("assets")
        l = numbers.get("liabilities")
        s = numbers.get("sales")
        cf = numbers.get("cash_flow")
        if a and l and a > 0:
            ratios["debt_to_assets"] = round(l / a, 4)
        if s and cf and s != 0:
            ratios["cash_flow_margin"] = round(cf / s, 4)
        return ratios


class PartialAggregator:
    NUMERIC_FIELDS = ("sales", "cash_flow", "assets", "liabilities")

    def aggregate(self, partials: List[Dict[str, Any]]) -> Dict[str, Any]:
        valid = [p for p in partials if p]
        if not valid:
            return {}
        base = valid[0]
        key_data = dict.fromkeys(self.NUMERIC_FIELDS, NO_DATA)
        summaries: List[str] = []
        factors: List[Dict[str, Any]] = []
        sources: List[Dict[str, Any]] = []
        missing, recs = set(), set()

        def pick_numeric(p: Dict[str, Any]):
            kd = p.get("key_data") or {}
            for f in self.NUMERIC_FIELDS:
                v = kd.get(f)
                if v and v != NO_DATA and key_data[f] == NO_DATA:
                    key_data[f] = v

        for p in valid:
            s = p.get("summary")
            if s:
                summaries.append(s)
            pick_numeric(p)
            factors.extend(p.get("factors") or [])
            sources.extend(p.get("sources") or [])
            missing.update(p.get("missing_data") or [])
            recs.update(p.get("recommendations") or [])

        merged = {
            **base,
            "summary": " | ".join(dict.fromkeys(summaries))[:800],
            "key_data": key_data,
            "factors": factors[:6],
            "sources": sources[:6],
            "missing_data": list(missing)[:10],
            "recommendations": list(recs)[:10],
        }
        return merged


class RiskScorer:
    PRIORITY = {"alto": 3, "medio": 2, "bajo": 1}

    def pick_best_risk(
        self, partials: List[Dict[str, Any]], current: Dict[str, Any]
    ) -> Dict[str, Any]:
        best_level = str(current.get("risk", "medio"))
        best_score = int(current.get("risk_score", 50))
        for p in partials:
            rl = p.get("risk")
            if isinstance(rl, str) and self.PRIORITY.get(rl, 0) > self.PRIORITY.get(
                best_level, 0
            ):
                best_level = rl
                best_score = int(p.get("risk_score", best_score))
        return {"risk": best_level, "risk_score": best_score}

    def compute_risk_score(self, ratios: Dict[str, float]) -> tuple[int, str, str]:
        base = 50
        rationale = []
        dta = ratios.get("debt_to_assets")
        if dta is not None:
            if dta <= 0.3:
                base += 15
                rationale.append(f"debt_to_assets={dta} muy bajo (+15)")
            elif dta <= 0.6:
                base += 8
                rationale.append(f"debt_to_assets={dta} moderado (+8)")
            elif dta <= 0.8:
                base += 0
                rationale.append(f"debt_to_assets={dta} aceptable (+0)")
            else:
                base -= 15
                rationale.append(f"debt_to_assets={dta} alto (-15)")
        cfm = ratios.get("cash_flow_margin")
        if cfm is not None:
            if cfm >= 0.25:
                base += 15
                rationale.append(f"cash_flow_margin={cfm} fuerte (+15)")
            elif cfm >= 0.15:
                base += 8
                rationale.append(f"cash_flow_margin={cfm} bueno (+8)")
            elif cfm >= 0.05:
                base += 0
                rationale.append(f"cash_flow_margin={cfm} bajo (+0)")
            else:
                base -= 10
                rationale.append(f"cash_flow_margin={cfm} crítico (-10)")
        score = max(0, min(100, int(round(base))))
        if score >= 70:
            level = "bajo"
        elif score >= 40:
            level = "medio"
        else:
            level = "alto"
        return score, level, "; ".join(rationale)
