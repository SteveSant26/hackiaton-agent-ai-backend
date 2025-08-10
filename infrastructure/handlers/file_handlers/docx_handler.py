from __future__ import annotations

from typing import Any, List

from application.common.text_utils import truncate_snippet
from domain.interfaces.file_handler import IFileHandler


class DocxFileHandler(IFileHandler):
    def can_handle(self, filename: str, content_type: str) -> bool:
        return filename.lower().endswith(".docx")

    async def handle(
        self, file_doc: Any, filename: str, content_type: str, data: bytes
    ):
        if file_doc and getattr(file_doc, "extracted_text", None):
            return self.format_cache(filename, file_doc.extracted_text), [], None
        text = self._extract_docx_text(data)
        if text:
            raw_cache = text[:20000]
            if file_doc:
                try:
                    file_doc.extracted_text = raw_cache
                    await file_doc.save()
                except Exception:  # pragma: no cover
                    pass
            return (
                f"DOCX {filename} texto extraído:\n" + truncate_snippet(text, 5000),
                [],
                None,
            )
        return f"DOCX {filename} sin contenido legible", [], None

    def format_cache(self, filename: str, cached_text: str) -> str:
        return f"DOCX {filename} texto extraído (cache):\n" + truncate_snippet(
            cached_text, 5000
        )

    def _extract_docx_text(self, data: bytes) -> str:
        try:
            import xml.etree.ElementTree as ET
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                if "word/document.xml" not in z.namelist():
                    return ""
                xml_data = z.read("word/document.xml")
            root = ET.fromstring(xml_data)
            texts = []
            for node in root.iter():
                if node.tag.endswith("}t") and node.text:
                    texts.append(node.text)
            return " ".join(texts)
        except Exception:
            return ""
