from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Enum, ForeignKey, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import PositionSide
from ..base import Base

if TYPE_CHECKING:
    from .account import Account
    from .asset import Asset


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("account_id", "asset_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    side: Mapped[PositionSide] = mapped_column(
        Enum(PositionSide, name="position_side"), nullable=False
    )
    amount: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False, default=0)
    avg_entry_price: Mapped[float | None] = mapped_column(Numeric(20, 8))
    unrealized_pnl: Mapped[float | None] = mapped_column(Numeric(20, 8))
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    account: Mapped["Account"] = relationship(back_populates="positions")
    asset: Mapped["Asset"] = relationship(back_populates="positions")
