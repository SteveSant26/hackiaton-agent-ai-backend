from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List

from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class ChunkProcessor:
    """Encapsula la lógica de dividir texto, invocar LLM por chunk y parsear salidas."""

    def __init__(self, splitter_factory: Callable[[], Any], chain):
        self._splitter_factory = splitter_factory
        self._chain = chain

    def build_chunks(self, text: str) -> List[str]:
        splitter = self._splitter_factory()
        return splitter.split_text(text)

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=1, max=8)
    )
    def _invoke(self, text: str, idx: int, total: int, retrieval_context: str) -> str:
        return self._chain.invoke(
            {
                "document_text": text,
                "chunk_index": idx,
                "total_chunks": total,
                "retrieval_context": retrieval_context,
            }
        )

    def _safe_json_slice(self, raw: str) -> str:
        start = raw.find("{")
        end = raw.rfind("}")
        return raw[start : end + 1] if start != -1 and end != -1 else raw

    def _parse(self, raw: str) -> Dict[str, Any]:
        js = self._safe_json_slice(raw)
        try:
            return json.loads(js)
        except Exception:
            return {}

    def run(self, text: str, retrieval_context: str) -> List[Dict[str, Any]]:
        chunks = self.build_chunks(text)
        total = len(chunks)
        out: List[Dict[str, Any]] = []
        for i, ch in enumerate(chunks):
            try:
                raw = self._invoke(ch, i, total, retrieval_context)
                out.append(self._parse(raw))
            except Exception as e:
                logger.warning(f"LLM chunk {i} failed: {e}")
        return out
