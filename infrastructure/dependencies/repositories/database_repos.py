"""
Proveedores de repositorios para acceso a datos.

Este módulo contiene las funciones que crean instancias de repositorios
configurados con las conexiones de base de datos apropiadas.
"""


from domain.repositories import IUserRepository
from domain.repositories.app_info_repository import IAppInfoRepository
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.db.repositories import (BeanieAppInfoRepository,
                                            BeanieCompanyRepository,
                                            BeanieUserRepository)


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


# Exportar todos los proveedores
__all__ = [
    "get_user_repository",
    "get_app_info_repository",
    "get_company_repository",
]
