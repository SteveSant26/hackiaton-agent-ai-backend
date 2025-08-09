import io

import pdfplumber
import requests

from domain.interfaces import IPDFHandler


class PDFHandler(IPDFHandler):
    def download_file(self, url: str) -> bytes:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        return r.content

    def pdf_to_text(self, pdf_bytes: bytes) -> str:
        text = []
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                text.append(page.extract_text() or "")
        return "\n".join(text)
