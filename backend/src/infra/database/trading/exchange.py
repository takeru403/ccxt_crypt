from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import MarketType

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from .account import Account
    from .asset import Asset


class Exchange(Base):
    __tablename__ = "exchanges"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    market_type: Mapped[MarketType] = mapped_column(pg_enum(MarketType, "market_type"), nullable=False)
    is_sandbox: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    assets: Mapped[list["Asset"]] = relationship(back_populates="exchange")
    accounts: Mapped[list["Account"]] = relationship(back_populates="exchange")
