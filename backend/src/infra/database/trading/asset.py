from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.trading import AssetType
from ..base import Base

if TYPE_CHECKING:
    from ..news.article import NewsArticle
    from .exchange import Exchange
    from .ohlcv import OHLCV
    from .order import Order
    from .position import Position
    from .strategy import StrategyRun


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("exchange_id", "symbol"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange_id: Mapped[int] = mapped_column(ForeignKey("exchanges.id"), nullable=False)
    asset_type: Mapped[AssetType] = mapped_column(
        Enum(AssetType, name="asset_type"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    base_asset: Mapped[str | None] = mapped_column(String(20))
    quote_asset: Mapped[str | None] = mapped_column(String(20))
    tick_size: Mapped[float | None] = mapped_column(Numeric(20, 10))
    lot_size: Mapped[float | None] = mapped_column(Numeric(20, 10))

    exchange: Mapped["Exchange"] = relationship(back_populates="assets")
    ohlcv_list: Mapped[list["OHLCV"]] = relationship(back_populates="asset")
    orders: Mapped[list["Order"]] = relationship(back_populates="asset")
    positions: Mapped[list["Position"]] = relationship(back_populates="asset")
    strategy_runs: Mapped[list["StrategyRun"]] = relationship(back_populates="asset")
    news_articles: Mapped[list["NewsArticle"]] = relationship(
        secondary="news_article_assets", back_populates="assets"
    )
