from decimal import Decimal

from pydantic import Field

from .base import DecimalVO


class Price(DecimalVO):
    """価格（非負のDecimal）。"""

    value: Decimal = Field(ge=Decimal("0"))


class Pnl(DecimalVO):
    """損益（正負どちらも許容するDecimal）。"""

    value: Decimal
