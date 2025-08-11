from __future__ import annotations
from abc import ABC, abstractmethod

class IFeatureEngineeringService(ABC):
    @abstractmethod
    def build_feature_vector(self, financials: list[dict] | None, reputation: dict | None, references: list[dict] | None, behavior: dict | None) -> dict: ...
    @abstractmethod
    def apply_imputation(self, features: dict) -> tuple[dict, list[str]]: ...
