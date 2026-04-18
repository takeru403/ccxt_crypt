from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base

if TYPE_CHECKING:
    from .account import Account


class Balance(Base):
    __tablename__ = "balances"
    __table_args__ = (Index("idx_balances_account_ts", "account_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    currency: Mapped[str] = mapped_column(String(20), nullable=False)
    total: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    free: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    used: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())

    account: Mapped["Account"] = relationship(back_populates="balances")
