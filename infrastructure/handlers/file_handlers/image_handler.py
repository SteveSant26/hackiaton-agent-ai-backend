from __future__ import annotations

import base64
import datetime
import io
from typing import Any, Dict, List, Optional, Tuple

from application.common.text_utils import truncate_snippet
from domain.interfaces.file_handler import IFileHandler

# Optional OCR deps: make imports lazy/optional to prevent startup failures
try:  # pragma: no cover - optional dependency
    import pytesseract  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    pytesseract = None  # type: ignore

try:  # pragma: no cover - optional dependency
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    Image = None  # type: ignore


class ImageFileHandler(IFileHandler):
    MAX_IMAGE_BYTES = 400_000

    def can_handle(self, filename: str, content_type: str) -> bool:
        return content_type.startswith("image/")

    async def handle(
        self,
        file_doc: Any,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
        part = self._image_part(content_type, data)
        ocr_text = await self._maybe_ocr(file_doc, data)
        display = f"[IMAGEN {filename}]" + (
            f"\n{truncate_snippet(ocr_text, 5000)}" if ocr_text else ""
        )
        raw_cache = ocr_text[:20000] if ocr_text else None
        if raw_cache and file_doc:
            try:  # cache
                file_doc.extracted_text = raw_cache
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:  # pragma: no cover - defensivo
                pass
        return display, [part], None  # raw_text_for_cache ya aplicado vía ocr

    def format_cache(self, filename: str, cached_text: str) -> str:  # override
        return f"IMAGEN {filename} (cache)\n" + truncate_snippet(cached_text, 5000)

    def _image_part(self, content_type: str, data: bytes):
        trimmed = data[: self.MAX_IMAGE_BYTES]
        b64 = base64.b64encode(trimmed).decode("utf-8")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{content_type};base64,{b64}"},
        }

    async def _maybe_ocr(self, file_doc, data: bytes) -> Optional[str]:
        if pytesseract is None or Image is None:
            return None
        if file_doc and getattr(file_doc, "extracted_text", None):
            return None
        try:
            img = Image.open(io.BytesIO(data))
            text = pytesseract.image_to_string(img)
            clean = text.strip()
            return clean if clean else None
        except Exception:  # pragma: no cover
            return None
