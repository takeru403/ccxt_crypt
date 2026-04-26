from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import RunStatus

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from ..news.analysis import NewsAnalysis
    from .account import Account
    from .asset import Asset
    from .order import Order


class Strategy(Base):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    params: Mapped[dict | None] = mapped_column(JSONB)

    runs: Mapped[list["StrategyRun"]] = relationship(back_populates="strategy")


class StrategyRun(Base):
    __tablename__ = "strategy_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    strategy_id: Mapped[int] = mapped_column(ForeignKey("strategies.id"), nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        pg_enum(RunStatus, "run_status"),
        nullable=False,
        default=RunStatus.RUNNING,
    )
    params_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    stopped_at: Mapped[datetime | None] = mapped_column()
    error_msg: Mapped[str | None] = mapped_column(Text)

    strategy: Mapped["Strategy"] = relationship(back_populates="runs")
    account: Mapped["Account"] = relationship(back_populates="strategy_runs")
    asset: Mapped["Asset"] = relationship(back_populates="strategy_runs")
    orders: Mapped[list["Order"]] = relationship(back_populates="strategy_run")
    news_analyses: Mapped[list["NewsAnalysis"]] = relationship(back_populates="strategy_run")
