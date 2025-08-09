from pydantic import BaseModel

from .derived_ratios import DerivedRatios
from .normalized_numbers import NormalizedNumbers
from .raw_values import RawValues


class ExtractedData(BaseModel):
    raw_values: RawValues
    normalized_numbers: NormalizedNumbers
    derived_ratios: DerivedRatios
