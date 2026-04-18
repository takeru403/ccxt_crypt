from decimal import Decimal

from pydantic import Field

from .base import DecimalVO


class Quantity(DecimalVO):
    """数量（非負のDecimal）。注文数量・残高・ポジションサイズに使用。"""

    value: Decimal = Field(ge=Decimal("0"))
