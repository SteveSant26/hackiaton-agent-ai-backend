from __future__ import annotations
from fastapi import APIRouter, Depends
from api.http.schemas.credit_application_schemas import (
    CreditApplicationCreateRequest,
    CreditApplicationCreateResponse,
    SimulationRequest,
    SimulationResponse,
)
from application.use_cases.submit_credit_application import SubmitCreditApplicationUseCase
from application.use_cases.compute_alt_score import ComputeAltScoreUseCase
from application.use_cases.simulate_scenario import SimulateScenarioUseCase
from infrastructure.db.repositories.alt_risk_score_repository import BeanieAltRiskScoreRepository
from infrastructure.db.repositories.credit_application_repository import BeanieCreditApplicationRepository
from infrastructure.db.repositories.scenario_simulation_repository import BeanieScenarioSimulationRepository
from domain.entities.scenario_simulation import ScenarioSimulationEntity
from application.use_cases.process_credit_application import ProcessCreditApplicationUseCase
from domain.exceptions.base import ResourceNotFoundError
from infrastructure.dependencies.use_cases.credit_use_cases import (
    get_submit_credit_application_use_case,
    get_compute_alt_score_use_case,
    get_simulate_scenario_use_case,
    get_process_credit_application_use_case,
)

router = APIRouter(prefix="/credit-applications", tags=["credit-applications"])

@router.post("/", response_model=CreditApplicationCreateResponse)
async def create_credit_application(
    body: CreditApplicationCreateRequest,
    use_case: SubmitCreditApplicationUseCase = Depends(get_submit_credit_application_use_case),
):
    result = await use_case.execute(body.model_dump())
    return CreditApplicationCreateResponse(**result)

@router.post("/{application_id}/simulate", response_model=SimulationResponse)
async def simulate_application(
    application_id: str,
    body: SimulationRequest,
    simulate_uc: SimulateScenarioUseCase = Depends(get_simulate_scenario_use_case),
    compute_uc: ComputeAltScoreUseCase = Depends(get_compute_alt_score_use_case),
):
    credit_repo = BeanieCreditApplicationRepository()
    app = await credit_repo.get_by_id(application_id)
    if not app:
        raise ResourceNotFoundError("Aplicación no encontrada")
    score_repo = BeanieAltRiskScoreRepository()
    last = await score_repo.get_last_for_company(app.tax_id)
    base_vector = {}
    base_score = None
    if last:
        base_score = last.score
        base_vector.update(last.dimension_breakdown)
    sim = await simulate_uc.execute(base_vector, body.deltas)
    score_delta = sim["score"] - base_score if base_score is not None else sim["score"]
    # Persistir escenario
    scenario_repo = BeanieScenarioSimulationRepository()
    scenario_entity = ScenarioSimulationEntity(
        id=application_id + "-" + str(len(body.deltas)),
        tax_id=app.tax_id,
        application_id=app.id,
        name="auto-sim",
        deltas=body.deltas,
        new_score=sim["score"],
        new_risk_class=sim["risk_class"],
        score_delta=score_delta,
        recommended_credit_limit=sim.get("recommended_credit_limit", 0.0),
    )
    await scenario_repo.save(scenario_entity)
    return SimulationResponse(
        new_score=sim["score"],
        new_risk_class=sim["risk_class"],
        score_delta=score_delta,
        recommended_credit_limit=sim.get("recommended_credit_limit", 0.0),
    )

@router.post("/{application_id}/process")
async def process_pipeline(
    application_id: str,
    use_case: ProcessCreditApplicationUseCase = Depends(get_process_credit_application_use_case),
):
    return await use_case.execute(application_id)
