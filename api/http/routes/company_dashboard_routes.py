from __future__ import annotations
from fastapi import APIRouter, Depends
from domain.repositories.score_repository import IScoreRepository
from infrastructure.db.repositories.alt_risk_score_repository import BeanieAltRiskScoreRepository

def get_score_repo() -> IScoreRepository:
    return BeanieAltRiskScoreRepository()

dashboard_router = APIRouter(prefix="/companies", tags=["dashboard"])

@dashboard_router.get("/{tax_id}/dashboard")
async def get_company_dashboard(tax_id: str, repo: IScoreRepository = Depends(get_score_repo)):
    score = await repo.get_last_for_company(tax_id)
    return {"tax_id": tax_id, "last_score": score.model_dump() if score else None}
