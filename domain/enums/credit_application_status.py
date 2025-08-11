from enum import Enum


class CreditApplicationStatus(str, Enum):
    SUBMITTED = "submitted"
    INGESTING = "ingesting_financials"
    ANALYZING = "analyzing"
    SCORED = "scored"
    COMPLETED = "completed"
    REJECTED = "rejected"
