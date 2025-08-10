from __future__ import annotations

from typing import Any, List

from application.common.text_utils import truncate_snippet
from domain.interfaces.file_handler import IFileHandler


class PptxFileHandler(IFileHandler):
    def can_handle(self, filename: str, content_type: str) -> bool:
        return filename.lower().endswith(".pptx")

    async def handle(
        self, file_doc: Any, filename: str, content_type: str, data: bytes
    ):
        if file_doc and getattr(file_doc, "extracted_text", None):
            return self.format_cache(filename, file_doc.extracted_text), [], None
        text = self._extract_pptx_text(data)
        if text:
            raw_cache = text[:20000]
            if file_doc:
                try:
                    file_doc.extracted_text = raw_cache
                    await file_doc.save()
                except Exception:  # pragma: no cover
                    pass
            return (
                f"PPTX {filename} texto extraído:\n" + truncate_snippet(text, 5000),
                [],
                None,
            )
        return f"PPTX {filename} (sin texto extraído)", [], None

    def format_cache(self, filename: str, cached_text: str) -> str:
        return f"PPTX {filename} (cache)\n" + truncate_snippet(cached_text, 5000)

    def _extract_pptx_text(self, data: bytes) -> str:
        try:
            import xml.etree.ElementTree as ET
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                slide_names = sorted(
                    [
                        n
                        for n in z.namelist()
                        if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                    ]
                )[:25]
                texts = []
                for idx, name in enumerate(slide_names, start=1):
                    xml_data = z.read(name)
                    root = ET.fromstring(xml_data)
                    parts: List[str] = []
                    for node in root.iter():
                        if node.tag.endswith("}t") and node.text:
                            val = node.text.strip()
                            if val:
                                parts.append(val)
                    if parts:
                        texts.append(f"[Slide {idx}] " + " | ".join(parts[:20]))
                return "\n".join(texts)
        except Exception:
            return ""
