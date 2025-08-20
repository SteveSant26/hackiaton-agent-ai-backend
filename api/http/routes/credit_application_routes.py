from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, status
import uuid
import logging
from api.http.schemas.credit_application_schemas import (
    CreditApplicationCreateRequest,
    CreditApplicationCreateResponse,
    SimulationRequest,
    SimulationResponse,
)
from application.use_cases.submit_credit_application import (
    SubmitCreditApplicationUseCase,
)
from application.use_cases.compute_alt_score import ComputeAltScoreUseCase
from application.use_cases.simulate_scenario import SimulateScenarioUseCase

from domain.entities.scenario_simulation import ScenarioSimulationEntity
from domain.entities.credit_application import CreditApplicationEntity
from application.use_cases.process_credit_application import (
    ProcessCreditApplicationUseCase,
)
from domain.exceptions.base import ResourceNotFoundError
from infrastructure.dependencies.use_cases.credit_use_cases import (
    get_submit_credit_application_use_case,
    get_compute_alt_score_use_case,
    get_simulate_scenario_use_case,
    get_process_credit_application_use_case,
    get_ingest_financials_use_case,
    get_run_social_scraping_use_case,
    get_run_nlp_extraction_use_case,
    get_build_feature_vector_use_case,
)
from application.use_cases.ingest_financials import IngestFinancialsUseCase
from application.use_cases.run_social_scraping import RunSocialScrapingUseCase
from application.use_cases.run_nlp_extraction import RunNLPExtractionUseCase
from application.use_cases.build_feature_vector import BuildFeatureVectorUseCase
from domain.repositories.financial_statement_repository import (
    IFinancialStatementRepository,
)
from domain.entities.alt_risk_score import AltRiskScoreEntity, DriverContribution
from infrastructure.dependencies.repositories.database_repos import (
    get_credit_application_repository,
    get_financial_statement_repository,
    get_alt_risk_score_repository,
    get_scenario_simulation_repository,
)
from api.http.schemas.pipeline_step_schemas import (
    IngestFinancialsRequest,
    IngestFinancialsResponseItem,
    SocialScrapeResponse,
    NLPExtractionRequest,
    NLPExtractionResponse,
    FeatureVectorBuildRequest,
    FeatureVectorBuildResponse,
    ScoreRequest,
    ScoreResponse,
)

logger = logging.getLogger(__name__)

# Deprecated: Credit application endpoints are no longer exposed; AI tools handle credit logic.
router = APIRouter(prefix="/credit-applications", tags=["DEPRECATED - Credit applications"])
NOT_FOUND_MSG = "Aplicación no encontrada"


async def get_credit_application(
    application_id: str,
) -> CreditApplicationEntity:
    repo = get_credit_application_repository()
    app = await repo.get_by_id(application_id)
    if not app:
        raise ResourceNotFoundError(NOT_FOUND_MSG)
    return app


@router.post(
    "/",
    response_model=CreditApplicationCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear solicitud de crédito",
)
async def create_credit_application(
    body: CreditApplicationCreateRequest,
    use_case: SubmitCreditApplicationUseCase = Depends(
        get_submit_credit_application_use_case
    ),
):
    result = await use_case.execute(body.model_dump())
    return CreditApplicationCreateResponse(**result)


@router.post(
    "/{application_id}/simulate",
    response_model=SimulationResponse,
    summary="Simular impacto de cambios en variables sobre el score",
)
async def simulate_application(
    application_id: str,
    body: SimulationRequest,
    app: CreditApplicationEntity = Depends(get_credit_application),
    simulate_uc: SimulateScenarioUseCase = Depends(get_simulate_scenario_use_case),
    compute_uc: ComputeAltScoreUseCase = Depends(get_compute_alt_score_use_case),
):
    if not body.deltas:
        raise HTTPException(
            status_code=400, detail="Se requiere al menos un delta para simular"
        )
    score_repo = get_alt_risk_score_repository()
    last = await score_repo.get_last_for_company(app.tax_id)
    base_vector = {}
    base_score = None
    if last:
        base_score = last.score
        base_vector.update(last.dimension_breakdown)
    sim = await simulate_uc.execute(base_vector, body.deltas)
    score_delta = sim["score"] - base_score if base_score is not None else sim["score"]
    # Persistir escenario
    scenario_repo = get_scenario_simulation_repository()
    scenario_entity = ScenarioSimulationEntity(
        id=f"{application_id}-sim-{uuid.uuid4().hex[:8]}",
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


@router.post(
    "/{application_id}/process",
    summary="Ejecuta el pipeline completo de procesamiento de la solicitud",
)
async def process_pipeline(
    application_id: str,
    app: CreditApplicationEntity = Depends(get_credit_application),
    use_case: ProcessCreditApplicationUseCase = Depends(
        get_process_credit_application_use_case
    ),
):
    return await use_case.execute(application_id)


# --- Pipeline paso a paso ---


@router.post(
    "/{application_id}/financials/ingest",
    response_model=list[IngestFinancialsResponseItem],
    summary="Ingerir estados financieros y calcular métricas derivadas",
)
async def ingest_financials(
    application_id: str,
    body: IngestFinancialsRequest,
    app: CreditApplicationEntity = Depends(get_credit_application),
    uc: IngestFinancialsUseCase = Depends(get_ingest_financials_use_case),
):
    entities = await uc.execute({"tax_id": app.tax_id, "statements": body.statements})
    return [
        IngestFinancialsResponseItem(
            id=e.id,
            period=e.period,
            sales=e.sales,
            cash_flow=e.cash_flow,
            assets=e.assets,
            liabilities=e.liabilities,
            equity=e.equity,
            op_margin=e.op_margin,
            liquidity_ratio=e.liquidity_ratio,
            debt_ratio=e.debt_ratio,
            income_volatility=e.income_volatility,
        )
        for e in entities
    ]


@router.post(
    "/{application_id}/social/scrape",
    response_model=SocialScrapeResponse,
    summary="Ejecutar scraping social de la empresa",
)
async def run_social_scrape(
    application_id: str,
    uc: RunSocialScrapingUseCase = Depends(get_run_social_scraping_use_case),
    app: CreditApplicationEntity = Depends(get_credit_application),
):
    handle = app.social_handle or ""
    snapshot = await uc.execute(handle)
    return SocialScrapeResponse(**snapshot)


@router.post(
    "/{application_id}/nlp/extract",
    response_model=NLPExtractionResponse,
    summary="Extraer métricas NLP de textos sociales",
)
async def run_nlp_extraction(
    application_id: str,
    body: NLPExtractionRequest,
    uc: RunNLPExtractionUseCase = Depends(get_run_nlp_extraction_use_case),
):
    # Dependencia app asegura existencia
    await get_credit_application(application_id)
    result = await uc.execute(body.model_dump())
    return NLPExtractionResponse(**result)


@router.post(
    "/{application_id}/feature-vector/build",
    response_model=FeatureVectorBuildResponse,
    summary="Construir vector de características consolidado",
)
async def build_feature_vector(
    application_id: str,
    body: FeatureVectorBuildRequest,
    uc: BuildFeatureVectorUseCase = Depends(get_build_feature_vector_use_case),
    fin_repo: IFinancialStatementRepository = Depends(
        get_financial_statement_repository
    ),
):
    app: CreditApplicationEntity = await get_credit_application(application_id)
    financials = [
        f.model_dump() for f in await fin_repo.get_latest(app.tax_id, limit=3)
    ]
    payload = {
        "financials": financials,
        "reputation": body.reputation or body.social_snapshot,
        "references": body.references or app.references_raw,
        "behavior": body.behavior,
    }
    result = await uc.execute(payload)
    return FeatureVectorBuildResponse(**result)


@router.post(
    "/{application_id}/score",
    response_model=ScoreResponse,
    summary="Calcular y persistir score alternativo manual",
)
async def compute_score_endpoint(
    application_id: str,
    body: ScoreRequest,
    score_uc: ComputeAltScoreUseCase = Depends(get_compute_alt_score_use_case),
):
    app: CreditApplicationEntity = await get_credit_application(application_id)
    result = await score_uc.execute(body.feature_vector)
    # Persistir score básico
    score_repo = get_alt_risk_score_repository()
    breakdown = result.get("dimension_breakdown") or {}
    drivers_raw = result.get("drivers", [])
    driver_contribs = []
    for d in drivers_raw:
        if isinstance(d, dict):
            name = d.get("dimension") or ""
            contrib = d.get("weighted_contribution", 0.0)
            driver_contribs.append(DriverContribution(name=name, contribution=contrib))
    entity = AltRiskScoreEntity(
        id=f"{application_id}-score",
        tax_id=app.tax_id,
        application_id=app.id,
        score=result["score"],
        risk_class=result["risk_class"],
        recommended_credit_limit=result.get("recommended_credit_limit", 0.0),
        dimension_breakdown=breakdown,
        driver_contributions=driver_contribs,
        missing_variables=result.get("missing", []),
    )
    try:
        await score_repo.save(entity)  # type: ignore[arg-type]
        score_source = "created"
    except Exception as e:  # pragma: no cover
        # Intentar update (idempotencia) si ya existe
        try:
            await score_repo.update(entity.id, entity)  # type: ignore[attr-defined]
            score_source = "updated"
        except Exception as e2:  # pragma: no cover
            logger.warning("No se pudo persistir score: %s / %s", e, e2)
            score_source = "not_persisted"
    enriched = {**result, "score_source": score_source}
    return ScoreResponse(**enriched)
