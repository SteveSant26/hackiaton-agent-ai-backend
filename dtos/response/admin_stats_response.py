from __future__ import annotations

from typing import Dict, List, TypedDict


class TimeSeriesPoint(TypedDict):
    date: str
    count: int


class AdminStatsResponseDTO(TypedDict):
    totals: Dict[str, int]
    files_breakdown: Dict[str, int]
    timeseries: Dict[str, List[TimeSeriesPoint]]
