from decimal import Decimal

from pydantic import field_validator

from src.domain.value_objects.base import DecimalVO


class Confidence(DecimalVO):
    """LLM判断の確信度（0.0〜1.0）のValue Object。"""

    @field_validator("value")
    @classmethod
    def must_be_between_0_and_1(cls, v: Decimal) -> Decimal:
        if not (Decimal("0") <= v <= Decimal("1")):
            raise ValueError(f"Confidence must be between 0 and 1, got {v}")
        return v
