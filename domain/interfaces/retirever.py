from abc import ABC, abstractmethod
from typing import List

from beanie import Document


class IRetriever(ABC):
    @abstractmethod
    async def retrieve(self, query: str) -> List[Document]:
        pass
