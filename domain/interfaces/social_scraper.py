from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol


class SocialSnapshot(dict):
    """Dynamic typing dict; includes follower_count, review_count_norm, etc. Basic social media metrics only."""


class ISocialScraper(ABC):
    @abstractmethod
    async def fetch(self, handle: str) -> SocialSnapshot:  # pragma: no cover - interface
        """Fetch snapshot for a public social/business profile.

        Should not raise if missing; returns snapshot with flag missing=True.
        """
        raise NotImplementedError


class SupportsBatch(Protocol):  # optional capability
    async def fetch_many(self, handles: list[str]) -> list[SocialSnapshot]: ...
