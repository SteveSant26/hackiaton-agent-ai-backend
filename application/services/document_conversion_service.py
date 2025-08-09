from __future__ import annotations

"""Service utilities to convert various office document formats to PDF.

Strategy:
1. Try unoconv (LibreOffice headless) if available in PATH for broad format support.
2. For .docx try docx2pdf if unoconv not present.
3. For .txt optionally wrap into minimal PDF (if reportlab installed) else keep raw bytes.

We raise a Domain-level DocumentConversionError so the global exception handler
can unify the HTTP response (no raises of HTTPException here).
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from domain.exceptions.base import DocumentConversionError


from domain.interfaces.document_converter import IDocumentConverter


class DocumentConversionService(IDocumentConverter):
    def __init__(self) -> None:
        self._has_unoconv = shutil.which("unoconv") is not None

    def to_pdf(self, data: bytes, filename: str) -> bytes:  # type: ignore[override]
        suffix = Path(filename).suffix.lower()
        if suffix == ".pdf":
            return data
        if suffix == ".txt":
            try:  # best effort simple PDF creation
                from io import BytesIO

                from reportlab.pdfgen import canvas  # type: ignore

                bio = BytesIO()
                c = canvas.Canvas(bio)
                text = data.decode("utf-8", errors="ignore").splitlines()[:800]
                y = 800
                for line in text:
                    c.drawString(40, y, line[:120])
                    y -= 14
                    if y < 40:
                        c.showPage()
                        y = 800
                c.save()
                return bio.getvalue()
            except Exception:
                return data
        if self._has_unoconv and suffix in {
            ".doc",
            ".docx",
            ".xls",
            ".xlsx",
            ".ppt",
            ".pptx",
            ".odt",
            ".ods",
            ".odp",
        }:
            return self._convert_with_unoconv(data, filename)
        if suffix == ".docx":
            return self._convert_docx2pdf(data, filename)
        raise DocumentConversionError(f"Formato no soportado para conversión: {suffix}")

    def _convert_with_unoconv(self, data: bytes, filename: str) -> bytes:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / filename
            dst = Path(tmp)
            src.write_bytes(data)
            cmd = ["unoconv", "-f", "pdf", "-o", str(dst), str(src)]
            try:
                subprocess.run(
                    cmd,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=60,
                )
            except subprocess.CalledProcessError as e:
                raise DocumentConversionError(
                    f"unoconv error: {e.stderr.decode(errors='ignore')}",
                    identifier="unoconv_error",
                )
            pdf_path = src.with_suffix(".pdf")
            if not pdf_path.exists():
                alt = Path(dst) / (src.stem + ".pdf")
                if alt.exists():
                    pdf_path = alt
            if not pdf_path.exists():
                raise DocumentConversionError(
                    "No se generó PDF con unoconv", identifier="unoconv_no_output"
                )
            return pdf_path.read_bytes()

    def _convert_docx2pdf(self, data: bytes, filename: str) -> bytes:
        import shutil
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / filename
            src.write_bytes(data)
            # CLI docx2pdf
            if shutil.which("docx2pdf"):
                out_pdf = Path(tmp) / (src.stem + ".pdf")
                cmd = ["docx2pdf", str(src), str(out_pdf)]
                subprocess.run(
                    cmd,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=60,
                )
                if not out_pdf.exists():
                    raise DocumentConversionError(
                        "docx2pdf no generó PDF", identifier="docx2pdf_no_output"
                    )
                return out_pdf.read_bytes()
            # Python library path
            try:
                from docx2pdf import convert  # type: ignore

                convert(str(src), str(Path(tmp)))
                out_pdf = Path(tmp) / (src.stem + ".pdf")
                if not out_pdf.exists():
                    raise DocumentConversionError(
                        "docx2pdf (lib) no generó PDF",
                        identifier="docx2pdf_lib_no_output",
                    )
                return out_pdf.read_bytes()
            except Exception as e:
                raise DocumentConversionError(
                    f"docx2pdf no disponible: {e}", identifier="docx2pdf_unavailable"
                )
