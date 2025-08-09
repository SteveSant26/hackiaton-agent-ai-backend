from pydantic import BaseModel
from .raw_values import RawValues
from .normalized_numbers import NormalizedNumbers
from .derived_ratios import DerivedRatios


class ExtractedData(BaseModel):
    raw_values: RawValues
    normalized_numbers: NormalizedNumbers
    derived_ratios: DerivedRatios
