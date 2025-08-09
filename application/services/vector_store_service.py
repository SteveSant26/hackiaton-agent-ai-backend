"""Minimal local vector store service.

Features:
 - Per-session in-memory vectors persisted to disk (npz) under configured path.
 - OpenAI embeddings (text-embedding-3-small by default) if API key present; graceful fallback to hash-based pseudo vectors.
 - Methods: add_document(session_id, file_id, text_chunks), similarity_search(query, top_k)

NOTES: This is a lightweight implementation; for production consider FAISS/Chroma.
"""
from __future__ import annotations
from typing import List, Tuple, Dict
import os, json, math, hashlib
from pathlib import Path
import numpy as np  # type: ignore

try:  # optional openai
    from openai import OpenAI  # type: ignore
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore


class VectorStoreService:
    def __init__(self, base_path: Path, embedding_model: str = "text-embedding-3-small"):
        self.base_path = base_path
        self.embedding_model = embedding_model
        self._memory: Dict[str, Dict[str, List]] = {}  # session_id -> {"embeddings": [np.array], "metas": [dict]}
        self._ready = True
        os.makedirs(self.base_path, exist_ok=True)
        self._client = None
        if OpenAI is not None and os.getenv("OPENAI_API_KEY"):
            try:
                self._client = OpenAI()
            except Exception:  # pragma: no cover
                self._client = None

    # --------------- Public API --------------- #
    def add_document(self, session_id: str, file_id: str, chunks: List[str]) -> int:
        if not chunks:
            return 0
        store = self._ensure_session_store(session_id)
        vectors = self._embed_texts(chunks)
        for vec, text in zip(vectors, chunks):
            store["embeddings"].append(vec)
            store["metas"].append({"file_id": file_id, "text": text})
        self._persist_session(session_id)
        return len(chunks)

    def similarity_search(self, session_id: str, query: str, top_k: int = 4) -> List[Tuple[str, float]]:
        store = self._memory.get(session_id)
        if not store or not store["embeddings"]:
            return []
        qvecs = self._embed_texts([query])
        q = qvecs[0]
        embs = store["embeddings"]
        sims: List[Tuple[int, float]] = []
        q_norm = np.linalg.norm(q) or 1.0
        for idx, v in enumerate(embs):
            denom = (np.linalg.norm(v) or 1.0) * q_norm
            sims.append((idx, float(np.dot(v, q) / denom)))
        sims.sort(key=lambda x: x[1], reverse=True)
        results: List[Tuple[str, float]] = []
        for idx, score in sims[:top_k]:
            meta = store["metas"][idx]
            snippet = meta["text"][:350]
            results.append((snippet, score))
        return results

    @property
    def ready(self) -> bool:  # pragma: no cover - trivial
        return self._ready

    # --------------- Internal Helpers --------------- #
    def _ensure_session_store(self, session_id: str):
        if session_id not in self._memory:
            self._memory[session_id] = {"embeddings": [], "metas": []}
            self._load_session(session_id)  # attempt load if exists
        return self._memory[session_id]

    def _embed_texts(self, texts: List[str]) -> List[np.ndarray]:
        """Embed list of texts using OpenAI if available else hash fallback."""
        if self._client is None:
            return [self._hash_embed(t) for t in texts]
        try:
            vectors: List[np.ndarray] = []
            for t in texts:
                resp = self._client.embeddings.create(model=self.embedding_model, input=t[:8000])  # type: ignore
                data = resp.data[0].embedding  # type: ignore
                vectors.append(np.array(data, dtype=np.float32))
            return vectors
        except Exception:  # pragma: no cover
            return [self._hash_embed(t) for t in texts]

    def _hash_embed(self, text: str, dims: int = 384) -> np.ndarray:
        # Simple reproducible hash -> vector (not semantic, fallback only)
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # repeat digest to fill dims
        needed = dims
        buf = (h * ((needed // len(h)) + 1))[:needed]
        arr = np.frombuffer(buf, dtype=np.uint8).astype(np.float32)
        arr = (arr - arr.mean()) / (arr.std() + 1e-6)
        return arr

    def _session_file(self, session_id: str) -> Path:
        return self.base_path / f"{session_id}.npz"

    def _persist_session(self, session_id: str) -> None:
        store = self._memory.get(session_id)
        if not store:
            return
        try:
            embs = np.stack(store["embeddings"]) if store["embeddings"] else np.zeros((0, 384), dtype=np.float32)
            metas_json = json.dumps(store["metas"], ensure_ascii=False)
            np.savez_compressed(self._session_file(session_id), embeddings=embs, metas=metas_json)
        except Exception:  # pragma: no cover
            pass

    def _load_session(self, session_id: str) -> None:
        f = self._session_file(session_id)
        if not f.exists():
            return
        try:
            data = np.load(f, allow_pickle=False)
            embs = data.get("embeddings")
            metas_json = data.get("metas").item()  # type: ignore
            metas = json.loads(metas_json)
            self._memory[session_id]["embeddings"] = [np.array(v, dtype=np.float32) for v in embs]
            self._memory[session_id]["metas"] = metas
        except Exception:  # pragma: no cover
            return
