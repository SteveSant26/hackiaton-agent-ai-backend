from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable, List, Optional

from langchain.schema import Document


class IVectorStore(ABC):
    """Contrato para un servicio de vector store usado en RAG.

    Implementaciones deben encargarse de persistencia, agregación de textos y
    recuperación semántica, ofreciendo además utilidades para construir un
    contexto de retrieval listo para inyectar al prompt.
    """

    @abstractmethod
    def add_texts(
        self, texts: List[str], metadatas: Optional[List[dict]] = None
    ) -> None:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def add_documents(self, docs: Iterable[Document]) -> None:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def similarity_search(
        self, query: str, k: int = 5
    ) -> List[Document]:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def similarity_search_by_ruc(
        self, ruc: str, query: str, k: int = 5
    ) -> List[Document]:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def as_retrieval_context(self, query: str, k: int = 5) -> str:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def as_retrieval_context_for_ruc(
        self, ruc: str, query: str, k: int = 5
    ) -> str:  # pragma: no cover
        raise NotImplementedError
