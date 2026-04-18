from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Enum, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import OrderSide, OrderStatus, OrderType
from ..base import Base

if TYPE_CHECKING:
    from .account import Account
    from .asset import Asset
    from .strategy import StrategyRun
    from .trade import Trade


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_account", "account_id", "status"),
        Index("idx_orders_exchange", "exchange_order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    exchange_order_id: Mapped[str | None] = mapped_column(String(100))
    side: Mapped[OrderSide] = mapped_column(
        Enum(OrderSide, name="order_side"), nullable=False
    )
    order_type: Mapped[OrderType] = mapped_column(
        Enum(OrderType, name="order_type"), nullable=False
    )
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status"),
        nullable=False,
        default=OrderStatus.OPEN,
    )
    amount: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    price: Mapped[float | None] = mapped_column(Numeric(20, 8))
    filled_amount: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False, default=0)
    avg_fill_price: Mapped[float | None] = mapped_column(Numeric(20, 8))
    fee: Mapped[float | None] = mapped_column(Numeric(20, 8))
    fee_currency: Mapped[str | None] = mapped_column(String(20))
    strategy_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("strategy_runs.id")
    )
    placed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column()

    account: Mapped["Account"] = relationship(back_populates="orders")
    asset: Mapped["Asset"] = relationship(back_populates="orders")
    strategy_run: Mapped["StrategyRun | None"] = relationship(back_populates="orders")
    trades: Mapped[list["Trade"]] = relationship(back_populates="order")
