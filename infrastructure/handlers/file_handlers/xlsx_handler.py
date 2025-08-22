from __future__ import annotations

from typing import Any, List

from application.common.text_utils import truncate_snippet
from domain.interfaces.file_handler import IFileHandler
import logging


class XlsxFileHandler(IFileHandler):
    def can_handle(self, filename: str, content_type: str) -> bool:
        return filename.lower().endswith(".xlsx")

    async def handle(
        self, file_doc: Any, filename: str, content_type: str, data: bytes
    ):
        if file_doc and getattr(file_doc, "extracted_text", None):
            return self.format_cache(filename, file_doc.extracted_text), [], None
        text = self._extract_xlsx_text(data)
        if text:
            raw_cache = text[:20000]
            return (
                f"XLSX {filename} resumen de celdas iniciales:\n"
                + truncate_snippet(text, 5000),
                [],
                raw_cache,
            )
        return f"XLSX {filename} (sin texto extraído)", [], None

    def format_cache(self, filename: str, cached_text: str) -> str:
        return f"XLSX {filename} (cache)\n" + truncate_snippet(cached_text, 5000)

    def _extract_xlsx_text(self, data: bytes) -> str:
        try:
            import xml.etree.ElementTree as ET
            import zipfile
            from io import BytesIO

            bio = BytesIO(data)
            with zipfile.ZipFile(bio) as z:
                sheets = self._xlsx_list_sheets(z)[:3]
                shared = self._xlsx_shared_strings(z)
                previews: List[str] = []
                for idx, sname in enumerate(sheets, start=1):
                    rows = self._xlsx_sheet_preview(z, sname, shared, 20)
                    if not rows:
                        continue
                    header = rows[0]
                    sample = rows[1:6]
                    header_line = ", ".join(header[:12])
                    sample_lines = [", ".join(r[:12]) for r in sample]
                    previews.append(
                        f"[Hoja {idx}] Encabezados: {header_line}\n"
                        + "\n".join(sample_lines)
                    )
                return "\n\n".join(previews)
        except Exception:
            logging.getLogger(__name__).exception(
                "[xlsx] Falló extracción de texto",
            )
            return ""

    # helpers
    def _xlsx_list_sheets(self, z):
        return sorted(
            [
                n
                for n in z.namelist()
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            ]
        )

    def _xlsx_shared_strings(self, z):
        import xml.etree.ElementTree as ET

        shared: List[str] = []
        if "xl/sharedStrings.xml" not in z.namelist():
            return shared
        try:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.iter():
                if si.tag.endswith("}t") and si.text:
                    shared.append(si.text)
        except Exception:
            logging.getLogger(__name__).exception("[xlsx] Falló parseo de sharedStrings.xml")
            return shared
        return shared

    def _xlsx_sheet_preview(self, z, sname: str, shared: List[str], limit: int):
        import xml.etree.ElementTree as ET

        try:
            root = ET.fromstring(z.read(sname))
        except Exception:
            logging.getLogger(__name__).exception(
                "[xlsx] Falló parseo de hoja",
                extra={"sheet": sname},
            )
            return []
        rows: List[List[str]] = []
        for r in [r for r in root.iter() if r.tag.endswith("}row")]:
            vals = self._xlsx_row_values(r, shared)
            if vals:
                rows.append(vals)
            if len(rows) >= limit:
                break
        return rows

    def _xlsx_row_values(self, row, shared: List[str]) -> List[str]:
        vals: List[str] = []
        for c in [c for c in row if c.tag.endswith("}c")]:
            v = self._xlsx_cell_value(c, shared)
            if v:
                vals.append(v)
        return vals

    def _xlsx_cell_value(self, c, shared: List[str]) -> str:
        t_attr = c.attrib.get("t")
        for ch in c:
            v_tag = getattr(ch, "tag", "")
            if v_tag.endswith("}v") and ch.text:
                return self._xlsx_value_v(ch.text, t_attr, shared)
            if v_tag.endswith("}is"):
                inline = self._xlsx_inline_strings(ch)
                if inline:
                    return inline
        return ""

    def _xlsx_value_v(self, raw: str, t_attr: str | None, shared: List[str]) -> str:
        if t_attr == "s":
            try:
                idx = int(raw)
                if idx < len(shared):
                    return shared[idx]
                return raw
            except Exception:  # pragma: no cover
                return raw
        return raw

    def _xlsx_inline_strings(self, ch) -> str:
        texts: List[str] = []
        for sub in ch.iter():
            if getattr(sub, "tag", "").endswith("}t") and sub.text:
                sv = sub.text.strip()
                if sv:
                    texts.append(sv)
        return " ".join(texts) if texts else ""
