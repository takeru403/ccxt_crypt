import re

from pydantic import Field, field_validator

from .base import StringVO

_TIMEFRAME_PATTERN = re.compile(r"^\d+[mhdwM]$")


class Timeframe(StringVO):
    """OHLCVの時間足（例: "1m", "5m", "1h", "4h", "1d", "1w"）。"""

    value: str = Field(min_length=2, max_length=5)

    @field_validator("value")
    @classmethod
    def must_be_valid_timeframe(cls, v: str) -> str:
        if not _TIMEFRAME_PATTERN.match(v):
            raise ValueError(f"Invalid timeframe format: {v!r}. Expected e.g. '1m','5m','1h','1d'.")
        return v
