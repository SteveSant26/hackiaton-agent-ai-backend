from enum import Enum


class RiskFactorType(str, Enum):
    FINANCIAL = "financiero"
    OPERATIONAL = "operativo"
    REPUTATIONAL = "reputacional"
    OTHER = "otro"
