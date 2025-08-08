from typing import Optional

from pydantic import Field

from ..base_filter import BaseFilterParams
from ..filter_dependency_factory import build_filter_dependency


class UserFilterParams(BaseFilterParams):
    """Filtros específicos para usuarios - hereda filtros base + específicos"""

    email: Optional[str] = Field(
        None, description="Filtrar por email (búsqueda parcial)"
    )

    def filter_email(self, query, model, value):
        return self.ilike_filter(query, model.email, value)


get_user_filter_params = build_filter_dependency(
    UserFilterParams,
)
