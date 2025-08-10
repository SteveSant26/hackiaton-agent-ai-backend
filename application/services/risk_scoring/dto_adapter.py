"""Adapter utilities to transform structured Pydantic request into flat payload.
"""

from __future__ import annotations

from typing import Any, Dict

from dtos.request.risk.risk_scoring_structured import \
    RiskScoringStructuredRequest


def structured_request_to_payload(req: RiskScoringStructuredRequest) -> Dict[str, Any]:
    d = req.model_dump()
    # Flatten nested sections keeping original keys for scorer
    flat: Dict[str, Any] = {"company": d.get("company")}
    for section_key, section_val in d.items():
        if isinstance(section_val, dict) and section_key != "company":
            flat.update(section_val)
    return flat


__all__ = ["structured_request_to_payload"]
