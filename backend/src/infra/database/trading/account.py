from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import AccountType

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from .balance import Balance
    from .exchange import Exchange
    from .order import Order
    from .position import Position
    from .strategy import StrategyRun


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange_id: Mapped[int] = mapped_column(ForeignKey("exchanges.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[AccountType] = mapped_column(pg_enum(AccountType, "account_type"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    exchange: Mapped["Exchange"] = relationship(back_populates="accounts")
    balances: Mapped[list["Balance"]] = relationship(back_populates="account")
    orders: Mapped[list["Order"]] = relationship(back_populates="account")
    positions: Mapped[list["Position"]] = relationship(back_populates="account")
    strategy_runs: Mapped[list["StrategyRun"]] = relationship(back_populates="account")
