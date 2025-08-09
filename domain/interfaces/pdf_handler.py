from abc import ABC, abstractmethod


class IPDFHandler(ABC):
    @abstractmethod
    def download_file(self, url: str) -> bytes:
        pass

    @abstractmethod
    def pdf_to_text(self, pdf_bytes: bytes) -> str:
        pass
