import io
import requests
import pdfplumber  # type: ignore

from domain.interfaces import IPDFHandler


class PDFHandler(IPDFHandler):
    def download_file(self, url: str) -> bytes:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        return r.content

    def pdf_to_text(self, pdf_bytes: bytes) -> str:
        if pdfplumber is None:
            return ""  # dependencia no disponible
        text: list[str] = []
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:  # type: ignore[attr-defined]
                for page in pdf.pages:  # type: ignore[union-attr]
                    text.append(page.extract_text() or "")
        except Exception:
            return ""
        return "\n".join(text)
