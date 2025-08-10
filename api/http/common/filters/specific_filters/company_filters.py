from typing import Optional

from pydantic import Field

from ..base_filter import BaseFilterParams
from ..filter_dependency_factory import build_filter_dependency


class CompanyFilterParams(BaseFilterParams):
    """Filtros específicos para compañías.

    Hereda filtros base (search, created_after, created_before) y añade
    campos propios de la entidad Company.
    """

    tax_id: Optional[str] = Field(
        None, description="Filtrar por RUC (coincidencia parcial, case-insensitive)"
    )
    business_name: Optional[str] = Field(
        None, description="Filtrar por razón social (parcial, case-insensitive)"
    )
    legal_status: Optional[str] = Field(
        None, description="Filtrar por estado legal (parcial, case-insensitive)"
    )
    ciiu: Optional[str] = Field(
        None, description="Filtrar por código CIIU (parcial, case-insensitive)"
    )
    company_type: Optional[str] = Field(
        None, description="Filtrar por tipo de compañía (parcial, case-insensitive)"
    )


get_company_filter_params = build_filter_dependency(CompanyFilterParams)
