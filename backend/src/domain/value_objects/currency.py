from pydantic import Field

from .base import StringVO


class Currency(StringVO):
    """通貨コード（例: "USDT", "BTC", "JPY"）。"""

    value: str = Field(min_length=2, max_length=20)
