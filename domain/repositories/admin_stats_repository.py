from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, TypedDict


class TimeSeriesPoint(TypedDict):
  date: str
  count: int


class AdminStats(TypedDict):
  totals: Dict[str, int]
  files_breakdown: Dict[str, int]
  timeseries: Dict[str, List[TimeSeriesPoint]]


class IAdminStatsRepository(ABC):
  @abstractmethod
  async def get_stats(self, days: int = 30) -> AdminStats: ...
