from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import AssetType

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from ..news.normalized_news import NormalizedNews
    from .exchange import Exchange
    from .lppls_state import LpplsState
    from .ohlcv import OHLCV
    from .order import Order
    from .position import Position
    from .sector_definition import SectorDefinition
    from .strategy import StrategyRun


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("exchange_id", "symbol"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange_id: Mapped[int] = mapped_column(ForeignKey("exchanges.id"), nullable=False)
    asset_type: Mapped[AssetType] = mapped_column(pg_enum(AssetType, "asset_type"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    base_asset: Mapped[str | None] = mapped_column(String(20))
    quote_asset: Mapped[str | None] = mapped_column(String(20))
    tick_size: Mapped[float | None] = mapped_column(Numeric(20, 10))
    lot_size: Mapped[float | None] = mapped_column(Numeric(20, 10))

    # 株式・ETF 向けメタデータ（crypto では NULL）
    sector_id: Mapped[int | None] = mapped_column(
        ForeignKey("sector_definitions.id"), comment="所属セクター (TOPIX17/GICS11 など)"
    )
    country_code: Mapped[str | None] = mapped_column(String(2), comment="上場国コード (JP, US など)")
    currency_code: Mapped[str | None] = mapped_column(String(3), comment="取引通貨コード (JPY, USD など)")

    exchange: Mapped["Exchange"] = relationship(back_populates="assets")
    sector: Mapped["SectorDefinition | None"] = relationship(back_populates="assets")
    ohlcv_list: Mapped[list["OHLCV"]] = relationship(back_populates="asset")
    orders: Mapped[list["Order"]] = relationship(back_populates="asset")
    positions: Mapped[list["Position"]] = relationship(back_populates="asset")
    strategy_runs: Mapped[list["StrategyRun"]] = relationship(back_populates="asset")
    lppls_states: Mapped[list["LpplsState"]] = relationship(back_populates="asset")
    normalized_news: Mapped[list["NormalizedNews"]] = relationship(
        secondary="normalized_news_assets", back_populates="assets"
    )
