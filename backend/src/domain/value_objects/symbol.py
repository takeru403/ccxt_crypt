from pydantic import Field

from .base import StringVO


class Symbol(StringVO):
    """取引ペアシンボル（例: "BTC/USDT", "7203.T"）。"""

    value: str = Field(min_length=1, max_length=50)
