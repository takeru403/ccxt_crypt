from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Column, ForeignKey, Index, Integer, String, Table, Text, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import ContentType, FetchMethod, ImportanceLevel, MarketScope

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from ..trading.asset import Asset
    from .analysis import NewsAnalysis
    from .raw_news import RawNews


normalized_news_assets = Table(
    "normalized_news_assets",
    Base.metadata,
    Column("news_id", BigInteger, ForeignKey("normalized_news.id", ondelete="CASCADE"), primary_key=True),
    Column("asset_id", Integer, ForeignKey("assets.id"), primary_key=True),
)


class NormalizedNews(Base):
    __tablename__ = "normalized_news"
    __table_args__ = (
        Index("idx_normalized_news_hash", "content_hash", unique=True),
        Index("idx_normalized_news_published", "source_published_at"),
        Index("idx_normalized_news_ingested", "ingested_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    raw_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("raw_news.id"), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    fetch_method: Mapped[FetchMethod] = mapped_column(pg_enum(FetchMethod, "fetch_method"), nullable=False)

    # 時刻（3つ全て必須）
    source_published_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    # コンテンツ
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    language: Mapped[str] = mapped_column(String(2), nullable=False, server_default="en")

    # 分類
    content_type: Mapped[ContentType] = mapped_column(
        pg_enum(ContentType, "content_type"), nullable=False, server_default="article"
    )
    market_scope: Mapped[MarketScope] = mapped_column(
        pg_enum(MarketScope, "market_scope"), nullable=False, server_default="single_asset"
    )
    importance_hint: Mapped[ImportanceLevel] = mapped_column(
        pg_enum(ImportanceLevel, "importance_level"), nullable=False, server_default="normal"
    )

    # ソース提供メタ
    raw_sentiment: Mapped[str | None] = mapped_column(String(20))
    source_domain: Mapped[str | None] = mapped_column(String(100))
    event_key: Mapped[str | None] = mapped_column(String(64))

    raw: Mapped["RawNews"] = relationship(back_populates="normalized")
    assets: Mapped[list["Asset"]] = relationship(secondary=normalized_news_assets, back_populates="normalized_news")
    analyses: Mapped[list["NewsAnalysis"]] = relationship(back_populates="news")
