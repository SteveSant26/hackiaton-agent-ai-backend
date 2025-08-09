from __future__ import annotations
from pathlib import Path
from typing import List, Iterable, Optional
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document
from infrastructure.core.settings_config import settings
from domain.interfaces.vector_store import IVectorStore
import os


class VectorStoreService(IVectorStore):
    """Implementación Chroma de IVectorStore para soporte RAG.

    Thin wrapper que desacopla la capa de aplicación del proveedor específico
    de embeddings / vector store y facilita mocking en tests.
    """

    def __init__(self, persist_path: Optional[Path] = None):
        self.agent_settings = settings.agent_settings
        self.path = persist_path or self.agent_settings.vectorstore_path
        self.path.mkdir(parents=True, exist_ok=True)
        self._embeddings = OpenAIEmbeddings(model=self.agent_settings.embedding_model)
        self._store = Chroma(
            collection_name="risk_context",
            embedding_function=self._embeddings,
            persist_directory=str(self.path),
        )

    def add_texts(
        self, texts: List[str], metadatas: Optional[List[dict]] = None
    ) -> None:
        metadatas = metadatas or [{} for _ in texts]
        self._store.add_texts(texts=texts, metadatas=metadatas)

    def add_documents(self, docs: Iterable[Document]) -> None:
        # Permite pasar IDs en metadata['doc_id'] para de-duplicar
        docs_list = list(docs)
        ids = []
        metas = []
        contents = []
        for d in docs_list:
            mid = (d.metadata or {}).get('doc_id')
            if mid:
                ids.append(str(mid))
            else:
                ids.append(None)
            metas.append(d.metadata)
            contents.append(d.page_content)
        # Chroma permite ids opcionales; filtramos None
        if any(ids):
            gen_ids = [f"auto-{i}" if i is None else i for i in ids]
            self._store.add_texts(contents, metadatas=metas, ids=gen_ids)
        else:
            self._store.add_texts(contents, metadatas=metas)

    def similarity_search(self, query: str, k: int = 5) -> List[Document]:
        return self._store.similarity_search(query, k=k)

    def similarity_search_by_ruc(
        self, ruc: str, query: str, k: int = 5
    ) -> List[Document]:
        """Usa filtro nativo del vector store por metadata ruc; fallback a post-filtro si falla."""
        try:
            # Chroma: where={'ruc': ruc}
            return self._store.similarity_search(
                query, k=k, filter={"ruc": ruc}
            )  # type: ignore[arg-type]
        except Exception:
            docs = self._store.similarity_search(query, k=20)
            filtered = [d for d in docs if (d.metadata or {}).get("ruc") == ruc]
            return filtered[:k] if filtered else docs[:k]

    def as_retrieval_context_for_ruc(self, ruc: str, query: str, k: int = 5) -> str:
        docs = self.similarity_search_by_ruc(ruc, query, k=k)
        blocks = []
        for i, d in enumerate(docs):
            meta = {k: v for k, v in (d.metadata or {}).items() if v}
            blocks.append(f"[DOC#{i}] {d.page_content}\nMETA: {meta}")
        return "\n\n".join(blocks)

    def as_retrieval_context(self, query: str, k: int = 5) -> str:
        docs = self.similarity_search(query, k=k)
        blocks = []
        for i, d in enumerate(docs):
            meta = {k: v for k, v in (d.metadata or {}).items() if v}
            blocks.append(f"[DOC#{i}] {d.page_content}\nMETA: {meta}")
        return "\n\n".join(blocks)
