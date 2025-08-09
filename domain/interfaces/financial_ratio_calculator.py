from abc import ABC, abstractmethod

class IFinancialRatioCalculator(ABC):
    @abstractmethod
    def compute_ratios(self, data: dict) -> dict:
        pass