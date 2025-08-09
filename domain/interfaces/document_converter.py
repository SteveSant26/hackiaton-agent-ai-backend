from __future__ import annotations

from abc import ABC, abstractmethod


class IDocumentConverter(ABC):
    """Interface for converting arbitrary document bytes into PDF bytes.

    Implementations should raise a DocumentConversionError (or subclass) when
    conversion fails or the format is unsupported. If the input is already a
    PDF, they should return it unchanged.
    """

    @abstractmethod
    def to_pdf(
        self, data: bytes, filename: str
    ) -> bytes:  # pragma: no cover - interface
        raise NotImplementedError


__all__ = ["IDocumentConverter"]
