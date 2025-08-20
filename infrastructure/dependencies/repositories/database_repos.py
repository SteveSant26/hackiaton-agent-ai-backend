from domain.repositories import (
    IScoreRepository,
    IScenarioSimulationRepository,
    IFinancialStatementRepository,
    ICreditApplicationRepository,
    IUserRepository,
    IAppInfoRepository,
    ICompanyRepository,
)
from domain.repositories.social_footprint_repository import ISocialFootprintRepository

from infrastructure.db.repositories import (
    BeanieAppInfoRepository,
    BeanieCompanyRepository,
    BeanieUserRepository,
    BeanieFinancialStatementRepository,
    BeanieCreditApplicationRepository,
    BeanieAltRiskScoreRepository,
    BeanieScenarioSimulationRepository,
)
from infrastructure.db.repositories.social_footprint_repository import SocialFootprintRepository


def get_user_repository() -> IUserRepository:
    """
    Proveedor para el repositorio de usuarios.

    Args:
        db: Sesión de base de datos inyectada

    Returns:
        IUserRepository: Repositorio de usuarios configurado
    """
    # Beanie is globally initialized in lifespan, so just return Beanie repo
    return BeanieUserRepository()


def get_app_info_repository() -> IAppInfoRepository:
    """
    Proveedor para el repositorio de información de la aplicación.

    Args:
        db: Sesión de base de datos inyectada

    Returns:
        IAppInfoRepository: Repositorio de información de la aplicación configurado
    """
    return BeanieAppInfoRepository()


def get_company_repository() -> ICompanyRepository:
    """Proveedor para el repositorio de empresas."""
    return BeanieCompanyRepository()


def get_credit_application_repository() -> ICreditApplicationRepository:
    """Proveedor para repositorio de solicitudes de crédito (abstracción)."""
    return BeanieCreditApplicationRepository()


def get_financial_statement_repository() -> IFinancialStatementRepository:
    """Proveedor para repositorio de estados financieros."""
    return BeanieFinancialStatementRepository()


def get_alt_risk_score_repository() -> IScoreRepository:
    """Proveedor para repositorio de puntajes alternativos."""
    return BeanieAltRiskScoreRepository()


def get_scenario_simulation_repository() -> IScenarioSimulationRepository:
    """Proveedor para repositorio de simulaciones de escenario."""
    return BeanieScenarioSimulationRepository()


def get_social_footprint_repository() -> ISocialFootprintRepository:
    """Proveedor para repositorio de footprints de redes sociales."""
    return SocialFootprintRepository()


# Exportar todos los proveedores
__all__ = [
    "get_user_repository",
    "get_app_info_repository",
    "get_company_repository",
    "get_credit_application_repository",
    "get_financial_statement_repository",
    "get_alt_risk_score_repository",
    "get_scenario_simulation_repository",
    "get_social_footprint_repository",
]
