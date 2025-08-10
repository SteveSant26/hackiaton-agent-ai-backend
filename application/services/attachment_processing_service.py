from __future__ import annotations

import base64
import datetime
import io
from typing import Any, Dict, List, Tuple

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from domain.interfaces.attachment_processing_service import IAttachmentProcessingService
from infrastructure.core.settings_config import settings
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.connection import _build_mongo_client
import infrastructure.db.beanie_state as beanie_state
from infrastructure.handlers.pdf_handler import PDFHandler  # added
from application.common.text_utils import (
    truncate_snippet,
    TRUNCATION_SUFFIX,
)  # shared constant

try:  # optional OCR
    import pytesseract  # type: ignore
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    pytesseract = None  # type: ignore
    Image = None  # type: ignore

try:  # optional PDF libs
    import fitz  # type: ignore
except Exception:  # pragma: no cover
    fitz = None  # type: ignore

try:
    from pypdf import PdfReader  # type: ignore
except Exception:  # pragma: no cover
    PdfReader = None  # type: ignore

# Using shared TRUNCATION_SUFFIX from text_utils


class AttachmentProcessingService(IAttachmentProcessingService):
    """Extrae texto e imágenes de archivos almacenados en GridFS."""

    def __init__(self) -> None:
        self._bucket: AsyncIOMotorGridFSBucket | None = None

    async def process(self, file_ids: List[str]) -> Tuple[List[Tuple[str, str]], List[Dict[str, Any]]]:  # type: ignore[override]
        text_blocks: List[Tuple[str, str]] = []
        image_parts: List[Dict[str, Any]] = []
        for fid in file_ids:
            try:
                t_block, imgs = await self._process_single(fid)
                if t_block:
                    text_blocks.append((fid, t_block))
                image_parts.extend(imgs)
            except Exception as e:  # pragma: no cover
                text_blocks.append((fid, f"[Archivo {fid} no procesado: {e}]"))
        return text_blocks, image_parts

    async def _process_single(self, fid: str) -> Tuple[str, List[Dict[str, Any]]]:
        file_doc = await self._maybe_file_doc(fid)
        data, meta = await self._fetch_file_bytes(fid)
        filename = meta.get("original_filename") or meta.get("filename") or fid
        content_type = (
            file_doc.content_type
            if file_doc
            else meta.get("content_type", "application/octet-stream")
        )
        lower_name = filename.lower()
        if content_type.startswith("image/"):
            return await self._handle_image(file_doc, filename, content_type, data)
        if content_type == "application/pdf" or lower_name.endswith(".pdf"):
            return await self._handle_pdf(file_doc, filename, data)
        if lower_name.endswith(".docx"):
            return await self._handle_docx(file_doc, filename, data)
        if lower_name.endswith(".pptx"):
            return await self._handle_pptx(file_doc, filename, data)
        if lower_name.endswith(".xlsx"):
            return await self._handle_xlsx(file_doc, filename, data)
        return self._handle_binary(filename, data)

    async def _get_bucket(self) -> AsyncIOMotorGridFSBucket:
        if self._bucket is None:
            client = _build_mongo_client()
            db = client[settings.database_settings.mongo_db_name]
            self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name="fs")
        return self._bucket

    async def _fetch_file_bytes(self, fid: str) -> Tuple[bytes, dict]:
        oid = ObjectId(fid)
        bucket = await self._get_bucket()
        grid_out = await bucket.open_download_stream(oid)
        data = await grid_out.read()
        metadata = getattr(grid_out, "metadata", {}) or {}
        metadata.setdefault("filename", getattr(grid_out, "filename", fid))
        return data, metadata

    async def _maybe_file_doc(self, fid: str) -> FileDocument | None:
        if not beanie_state.beanie_initialized:
            return None
        try:
            return await FileDocument.find_one({"file_id": ObjectId(fid)})
        except Exception:
            return None

    async def _handle_image(
        self, file_doc, filename: str, content_type: str, data: bytes
    ):
        img_part = self._image_part(filename, content_type, data)
        ocr_text = await self._maybe_ocr(file_doc, data)
        text_label = f"[IMAGEN {filename}]" + (f"\n{ocr_text}" if ocr_text else "")
        return text_label, [img_part]

    async def _handle_pdf(self, file_doc, filename: str, data: bytes):
        if file_doc and file_doc.extracted_text:
            return (
                f"[PDF {filename} cache]\n"
                + truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        pdf_handler = PDFHandler()
        text = ""
        try:
            text = pdf_handler.pdf_to_text(data)
        except Exception:
            text = ""
        if text:
            snippet = truncate_snippet(text, 5000)
            if file_doc:
                try:
                    file_doc.extracted_text = text[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return (f"PDF {filename} texto extraído:\n{snippet}", [])
        text_block, imgs = self._pdf_to_parts(filename, data)
        if file_doc and text_block.startswith("PDF"):
            body = text_block.split("\n", 1)[1] if "\n" in text_block else text_block
            try:
                file_doc.extracted_text = body[:20000]
                file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                await file_doc.save()
            except Exception:
                pass
        return text_block, imgs

    async def _handle_docx(self, file_doc, filename: str, data: bytes):
        if file_doc and file_doc.extracted_text:
            return (
                f"DOCX {filename} texto extraído (cache):\n"
                + truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        text = self._extract_docx_text(data)
        if text:
            snippet = truncate_snippet(text, 5000)
            try:
                if file_doc:
                    file_doc.extracted_text = text[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
            except Exception:
                pass
            return (f"DOCX {filename} texto extraído:\n{snippet}", [])
        return ("DOCX sin contenido legible", [])

    async def _handle_pptx(self, file_doc, filename: str, data: bytes):
        text = self._extract_pptx_text(data)
        if file_doc and file_doc.extracted_text:
            return (
                f"PPTX {filename} (cache)\n"
                + truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        if text:
            snippet = truncate_snippet(text, 5000)
            try:
                if file_doc:
                    file_doc.extracted_text = text[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
            except Exception:
                pass
            return (f"PPTX {filename} texto extraído:\n{snippet}", [])
        return (f"PPTX {filename} (sin texto extraído)", [])

    async def _handle_xlsx(self, file_doc, filename: str, data: bytes):
        text = self._extract_xlsx_text(data)
        if file_doc and file_doc.extracted_text:
            return (
                f"XLSX {filename} (cache)\n"
                + truncate_snippet(file_doc.extracted_text, 5000),
                [],
            )
        if text:
            snippet = truncate_snippet(text, 5000)
            try:
                if file_doc:
                    file_doc.extracted_text = text[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
            except Exception:
                pass
            return (f"XLSX {filename} resumen de celdas iniciales:\n{snippet}", [])
        return (f"XLSX {filename} (sin texto extraído)", [])

    def _handle_binary(self, filename: str, data: bytes):
        b64 = base64.b64encode(data[:120000]).decode("utf-8")
        return (
            f"[BIN {filename}] primeros {len(data[:120000])} bytes base64: {b64[:200]}...",
            [],
        )

    async def _maybe_ocr(self, file_doc, data: bytes):
        if pytesseract is None or Image is None:
            return None
        if file_doc and file_doc.extracted_text:
            return None
        try:
            img = Image.open(io.BytesIO(data))
            text = pytesseract.image_to_string(img)
            clean = text.strip()
            if clean and file_doc:
                try:
                    file_doc.extracted_text = clean[:20000]
                    file_doc.extracted_at = datetime.datetime.now(datetime.timezone.utc)
                    await file_doc.save()
                except Exception:
                    pass
            return clean if clean else None
        except Exception:
            return None

    def _pdf_to_parts(self, filename: str, data: bytes):
        text = self._extract_pdf_text(data, max_pages=20, max_chars=20000)
        if text:
            snippet = truncate_snippet(text, 5000)
            return (f"PDF {filename} texto extraído:\n{snippet}", [])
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
                    )
            except Exception:
                pass
        return (f"PDF {filename} sin texto detectable", [])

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

    def _extract_pptx_text(self, data: bytes) -> str:
        try:
            import zipfile
            from io import BytesIO
            import xml.etree.ElementTree as ET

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

    def _extract_xlsx_text(self, data: bytes) -> str:
        """Ligera extracción de previews de XLSX (máx 3 hojas, 20 filas).

        Simplificada para reducir complejidad cognitiva: delega parsing de celdas a helpers.
        """
        try:
            import zipfile
            from io import BytesIO
            import xml.etree.ElementTree as ET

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
            return ""

    # ---- XLSX small helpers ---- #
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
            return shared
        return shared

    def _xlsx_sheet_preview(self, z, sname: str, shared: List[str], limit: int):
        import xml.etree.ElementTree as ET

        try:
            root = ET.fromstring(z.read(sname))
        except Exception:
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
            v_tag = ch.tag if hasattr(ch, "tag") else ""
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
            except Exception:  # pragma: no cover - defensive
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

    def _image_part(self, _filename_unused: str, content_type: str, data: bytes):
        MAX_BYTES = 400_000
        trimmed = data[:MAX_BYTES]
        b64 = base64.b64encode(trimmed).decode("utf-8")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{content_type};base64,{b64}"},
        }
