from __future__ import annotations

import base64
import datetime
import io
from typing import Any, Dict, List, Optional, Tuple

from application.common.text_utils import truncate_snippet
from domain.interfaces.file_handler import IFileHandler

# PyMuPDF import (module name is `fitz`). Some environments mistakenly install a different `fitz` package.
# Guard the import so the handler still works (text extraction via pypdf) even if PyMuPDF is missing.
try:  # pragma: no cover - environment-specific
    import fitz  # type: ignore
except Exception:  # pragma: no cover
    fitz = None  # type: ignore[assignment]

from pypdf import PdfReader  # type: ignore


class PDFHandler(IFileHandler):
    def __init__(self) -> None:  # kept for symmetry / future config
        pass

    def can_handle(self, filename: str, content_type: str) -> bool:
        return content_type == "application/pdf" or filename.lower().endswith(".pdf")

    async def handle(
        self,
        file_doc: Any,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
        # Intento de extracción directa (rápida) primero
        text = self._extract_pdf_text(data, max_pages=20, max_chars=20000)
        if text:
            snippet = truncate_snippet(text, 5000)
            raw_cache = text[:20000]
            if file_doc:
                try:
                    file_doc.extracted_text = raw_cache
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:  # pragma: no cover
                    pass
            return f"PDF {filename} texto extraído:\n{snippet}", [], None
        return self._pdf_to_parts(filename, data)

    def format_cache(self, filename: str, cached_text: str) -> str:  # override
        return f"PDF {filename} cache\n" + truncate_snippet(cached_text, 5000)

    # ---- Helper original simplificado ---- #
    def _pdf_to_parts(
        self, filename: str, data: bytes
    ) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
        text = self._extract_pdf_text(data, max_pages=20, max_chars=20000)
        if text:
            snippet = truncate_snippet(text, 5000)
            return (f"PDF {filename} texto extraído:\n{snippet}", [], text[:20000])
        if fitz is not None:
            try:  # pragma: no cover
                doc = fitz.open(stream=data, filetype="pdf")
                parts: List[Dict[str, Any]] = []
                for i, page in enumerate(doc.pages()):
                    if i >= 4:
                        break
                    pix = page.get_pixmap(matrix=fitz.Matrix(120 / 72, 120 / 72))
                    img_bytes = pix.tobytes("png")
                    b64 = base64.b64encode(img_bytes).decode("utf-8")
                    parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        }
                    )
                if parts:
                    return (
                        f"PDF {filename} convertido a imágenes (sin texto detectable)",
                        parts,
                        None,
                    )
            except Exception:
                pass
        return (f"PDF {filename} sin texto detectable", [], None)

    def _extract_pdf_text(self, data: bytes, max_pages: int, max_chars: int) -> str:
        if PdfReader is None:
            return ""
        try:
            reader = PdfReader(io.BytesIO(data))
            buf: List[str] = []
            total = 0
            for page in reader.pages[:max_pages]:
                page_text = (page.extract_text() or "").strip()
                if not page_text:
                    continue
                if total + len(page_text) > max_chars:
                    remaining = max_chars - total
                    if remaining > 0:
                        buf.append(page_text[:remaining])
                    break
                buf.append(page_text)
                total += len(page_text)
            return "\n".join(buf)
        except Exception:
            return ""
