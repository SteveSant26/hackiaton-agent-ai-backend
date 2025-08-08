from abc import ABC, abstractmethod
from typing import Dict

class CompanyDataSource(ABC):
    @abstractmethod
    async def get_company_info_by_ruc(self, ruc: str) -> Dict:
        pass
