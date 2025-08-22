from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
import logging

# Optional numpy: allow backend to run without heavy deps
try:  # pragma: no cover - optional dependency
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    np = None  # type: ignore

from domain.interfaces.vector_store import IVectorStore
from infrastructure.core.settings_config import settings

try:  # langchain / chroma optional
    from langchain_chroma import Chroma
    from langchain_core.documents import Document
    from langchain_openai import OpenAIEmbeddings
except Exception:  # pragma: no cover
    Chroma = None  # type: ignore
    OpenAIEmbeddings = None  # type: ignore
    Document = object  # type: ignore


class VectorStoreService(IVectorStore):
    """Servicio unificado de Vector Store.

    Características:
    - Modo Chroma + OpenAIEmbeddings (si dependencias y API key presentes).
    - Fallback local ligero (hash embeddings + persistencia npz por sesión) sin dependencias externas.
    - API de IVectorStore (add_texts, add_documents, similarity_search, filtros por ruc y context builders).
    """

    def __init__(
        self,
        persist_path: Optional[Path] = None,
        embedding_model: Optional[str] = None,
        *,
        force_local: bool = False,
    ):
        self.agent_settings = settings.agent_settings
        self.path = persist_path or self.agent_settings.vectorstore_path
        self.path.mkdir(parents=True, exist_ok=True)
        self.embedding_model = embedding_model or self.agent_settings.embedding_model
        self._mode = "local"
        self._store = None
        self._embeddings = None
        self._memory: Dict[str, Dict[str, List]] = {}

        # Intentar modo avanzado (Chroma + OpenAI)
        if not force_local:
            if (
                Chroma is not None
                and OpenAIEmbeddings is not None
                and os.getenv("OPENAI_API_KEY")
            ):
                try:
                    self._embeddings = OpenAIEmbeddings(model=self.embedding_model)
                    self._store = Chroma(
                        collection_name="risk_context",
                        embedding_function=self._embeddings,
                        persist_directory=str(self.path),
                    )
                    self._mode = "chroma"
                except Exception:  # pragma: no cover
                    self._mode = "local"
        # En modo local: auto-cargar sesiones persistidas (ej. "__all__.npz")
        if self._mode == "local":
            self._autoload_local_store()

    # ---------------- API IVectorStore (modo cromático o local) ---------------- #
    def add_texts(
        self, texts: List[str], metadatas: Optional[List[dict]] = None
    ) -> None:
        """Indexa textos.

        Cambios clave (RAG correctness):
        - En modo local ahora se respeta session_id (si viene en metadata) para evitar
          contaminación cruzada entre sesiones. Antes todo iba a "__all__" dificultando
          el filtrado y degradando recall/precision.
        - Se persiste cada sesión por separado para permitir evasión de carga completa
          en retrieval y reducir latencia.
        """
        metadatas = metadatas or [{} for _ in texts]
        if self._mode == "chroma" and self._store is not None:
            self._store.add_texts(texts=texts, metadatas=metadatas)
            return
        # local mode with per-session segregation
        for text, meta in zip(texts, metadatas):
            meta = meta or {}
            session_id = meta.get("session_id") or "__all__"
            store = self._ensure_session_store(session_id)
            vec = self._hash_embed(text)
            store["embeddings"].append(vec)
            meta_safe = {k: v for k, v in meta.items() if v is not None}
            meta_rec = {"file_id": meta_safe.get("file_id", "manual"), "text": text}
            meta_rec.update(meta_safe)
            store["metas"].append(meta_rec)
        # Persist all touched sessions
        touched = {(m or {}).get("session_id") or "__all__" for m in metadatas}
        for sid in touched:
            self._persist_session(sid)

    def add_documents(self, docs: Iterable[Document]) -> None:  # type: ignore[override]
        if self._mode != "chroma" or self._store is None:
            # local: preservar metadata en la sesión global "__all__"
            store = self._ensure_session_store("__all__")
            for d in docs:
                content = getattr(d, "page_content", str(d))
                meta = getattr(d, "metadata", {}) or {}
                vec = self._hash_embed(content)
                store["embeddings"].append(vec)
                meta_safe = {k: v for k, v in meta.items() if v is not None}
                store["metas"].append({"file_id": "doc", "text": content, **meta_safe})
            self._persist_session("__all__")
            return
        docs_list = list(docs)
        contents = [getattr(d, "page_content", str(d)) for d in docs_list]
        metas = [getattr(d, "metadata", {}) or {} for d in docs_list]
        ids_raw = [m.get("doc_id") for m in metas]
        if any(ids_raw):
            ids = [str(i) if i else f"auto-{idx}" for idx, i in enumerate(ids_raw)]
            self._store.add_texts(contents, metadatas=metas, ids=ids)
        else:
            self._store.add_texts(contents, metadatas=metas)

    def similarity_search(self, query: str, k: int = 5):  # type: ignore[override]
        if self._mode == "chroma" and self._store is not None:
            return self._store.similarity_search(query, k=k)
        # local: usar helper sobre todas las sesiones
        all_vectors = []
        all_metas: List[Dict] = []
        for store in self._memory.values():
            embs = store.get("embeddings", [])
            metas = store.get("metas", [])
            for v, m in zip(embs, metas):
                all_vectors.append(v)
                all_metas.append(m)
        return self._similarity_from_vectors(all_vectors, all_metas, query, k)

    def similarity_search_by_session(self, session_id: str, query: str, k: int = 5):
        """Similarity search restringida a una sesión (optimiza precisión y aislamiento)."""
        if not session_id:
            return self.similarity_search(query, k=k)
        if self._mode == "chroma" and self._store is not None:
            try:
                return self._store.similarity_search(query, k=k, filter={"session_id": session_id})  # type: ignore[arg-type]
            except Exception:  # pragma: no cover
                return self._store.similarity_search(query, k=k)
        # local: sólo embeddings de la sesión (fallback global si vacío)
        target_store = self._memory.get(session_id) or self._memory.get("__all__")
        vectors = target_store.get("embeddings", []) if target_store else []  # type: ignore[assignment]
        metas = target_store.get("metas", []) if target_store else []  # type: ignore[assignment]
        return self._similarity_from_vectors(vectors, metas, query, k)

    # ---------------- Internal similarity helper (local mode) ---------------- #
    def _similarity_from_vectors(self, vectors, metas, query: str, k: int):
        if not vectors:
            return []
        qvec = self._hash_embed(query)
        # pure-Python cosine if numpy is unavailable
        if np is None:
            def _dot(a, b):
                return sum(float(x) * float(y) for x, y in zip(a, b))
            def _norm(a):
                return (sum(float(x) * float(x) for x in a) ** 0.5) or 1.0
            q_norm = _norm(qvec)
            sims = []
            for idx, v in enumerate(vectors):
                denom = _norm(v) * q_norm
                sims.append((idx, float(_dot(v, qvec) / denom)))
        else:
            q_norm = np.linalg.norm(qvec) or 1.0
            # compute cosine similarities
            sims = []
            for idx, v in enumerate(vectors):
                denom = (np.linalg.norm(v) or 1.0) * q_norm
                sims.append((idx, float(np.dot(v, qvec) / denom)))
        sims.sort(key=lambda x: x[1], reverse=True)
        result = []
        for idx, _score in sims[:k]:
            meta = metas[idx]

            class _Doc:
                page_content = meta.get("text", "")
                metadata = {k: v for k, v in meta.items() if k != "text"}

            result.append(_Doc())
        return result

    def similarity_search_by_ruc(self, ruc: str, query: str, k: int = 5):  # type: ignore[override]
        if self._mode == "chroma" and self._store is not None:
            try:
                return self._store.similarity_search(query, k=k, filter={"ruc": ruc})  # type: ignore[arg-type]
            except Exception:  # pragma: no cover
                logging.getLogger(__name__).exception(
                    "[vectorstore] Filtro por RUC falló, usando fallback post-filter",
                    extra={"ruc": ruc, "k": k},
                )
            docs = self._store.similarity_search(query, k=20)
            filtered = [
                d
                for d in docs
                if (getattr(d, "metadata", None) or {}).get("ruc") == ruc
            ]
            return filtered[:k] if filtered else docs[:k]
        # local: post filtro sobre metadata
        docs = self.similarity_search(query, k=20)
        filtered = [
            d for d in docs if (getattr(d, "metadata", None) or {}).get("ruc") == ruc
        ]
        return filtered[:k] if filtered else docs[:k]

    def as_retrieval_context_for_ruc(self, ruc: str, query: str, k: int = 5) -> str:
        docs = self.similarity_search_by_ruc(ruc, query, k=k)
        blocks = []
        for i, d in enumerate(docs):
            metadata = getattr(d, "metadata", {}) or {}
            page_content = getattr(d, "page_content", "")
            meta = {k: v for k, v in metadata.items() if v}
            blocks.append(f"[DOC#{i}] {page_content}\nMETA: {meta}")
        return "\n\n".join(blocks)

    def as_retrieval_context(self, query: str, k: int = 5) -> str:
        docs = self.similarity_search(query, k=k)
        blocks = []
        for i, d in enumerate(docs):
            metadata = getattr(d, "metadata", {}) or {}
            page_content = getattr(d, "page_content", "")
            meta = {k: v for k, v in metadata.items() if v}
            blocks.append(f"[DOC#{i}] {page_content}\nMETA: {meta}")
        return "\n\n".join(blocks)

    # ---------------- Local fallback helpers ---------------- #
    def _ensure_session_store(self, session_id: str):
        if session_id not in self._memory:
            self._memory[session_id] = {"embeddings": [], "metas": []}
            self._load_session(session_id)
        return self._memory[session_id]

    def _hash_embed(self, text: str, dims: int = 384):  # type: ignore[override]
        h = hashlib.sha256(text.encode("utf-8")).digest()
        needed = dims
        buf = (h * ((needed // len(h)) + 1))[:needed]
        if np is None:
            # Pure-Python normalized vector
            arr = [float(b) for b in buf]
            n = len(arr) or 1
            mean = sum(arr) / n
            var = sum((x - mean) ** 2 for x in arr) / n
            std = (var ** 0.5) or 1e-6
            return [(x - mean) / std for x in arr]
        arr_np = np.frombuffer(buf, dtype=np.uint8).astype(np.float32)
        arr_np = (arr_np - arr_np.mean()) / (arr_np.std() + 1e-6)
        return arr_np

    def _session_file(self, session_id: str) -> Path:
        return self.path / f"{session_id}.npz"

    def _persist_session(self, session_id: str) -> None:
        if self._mode != "local" or np is None:
            return
        store = self._memory.get(session_id)
        if not store:
            return
        try:
            embs = (
                np.stack(store["embeddings"]) if store["embeddings"] else np.zeros((0, 384), dtype=np.float32)
            )
            metas_json = json.dumps(store["metas"], ensure_ascii=False)
            np.savez_compressed(
                self._session_file(session_id), embeddings=embs, metas=metas_json
            )
        except Exception:  # pragma: no cover
            logging.getLogger(__name__).exception(
                "[vectorstore] Persistencia de sesión falló",
                extra={"session_id": session_id, "path": str(self._session_file(session_id))},
            )

    def _load_session(self, session_id: str) -> None:
        if self._mode != "local" or np is None:
            return
        f = self._session_file(session_id)
        if not f.exists():
            return
        try:
            data = np.load(f, allow_pickle=False)
            embs = data.get("embeddings")
            metas_json = data.get("metas").item()  # type: ignore
            metas = json.loads(metas_json)
            self._memory[session_id]["embeddings"] = [
                np.array(v, dtype=np.float32) for v in embs
            ]
            self._memory[session_id]["metas"] = metas
        except Exception:  # pragma: no cover
            return

    def _autoload_local_store(self) -> None:
        """Carga en memoria todas las sesiones .npz disponibles en el directorio persistido.

        Esto permite que datos ingestados por procesos externos (scripts) estén disponibles
        al iniciar el servicio en modo local.
        """
        try:
            for f in self.path.glob("*.npz"):
                sid = f.stem
                self._ensure_session_store(sid)
        except Exception:
            # no bloquear si hay problemas de lectura
            logging.getLogger(__name__).exception(
                "[vectorstore] Autoload de sesiones .npz falló",
                extra={"path": str(self.path)},
            )

    # Utilidad para tests o diagnósticos
    @property
    def mode(self) -> str:
        return self._mode
