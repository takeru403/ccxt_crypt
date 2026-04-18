from decimal import Decimal

from pydantic import Field

from .base import DecimalVO


class Fee(DecimalVO):
    """取引手数料（非負のDecimal）。注文・約定ごとに発生するコスト。"""

    value: Decimal = Field(ge=Decimal("0"))
