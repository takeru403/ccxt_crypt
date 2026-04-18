from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base

if TYPE_CHECKING:
    from .order import Order


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("orders.id"), nullable=False
    )
    exchange_trade_id: Mapped[str | None] = mapped_column(String(100))
    price: Mapped[float] = mapped_column(Numeric(20, 8), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    fee: Mapped[float | None] = mapped_column(Numeric(20, 8))
    fee_currency: Mapped[str | None] = mapped_column(String(20))
    executed_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )

    order: Mapped["Order"] = relationship(back_populates="trades")
