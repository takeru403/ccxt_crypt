from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Column, Enum, ForeignKey, Index, Integer, String, Table, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import NewsSentiment
from ..base import Base

if TYPE_CHECKING:
    from ..trading.asset import Asset
    from .analysis import NewsAnalysis
    from .source import NewsSource


news_article_assets = Table(
    "news_article_assets",
    Base.metadata,
    Column("article_id", BigInteger, ForeignKey("news_articles.id", ondelete="CASCADE"), primary_key=True),
    Column("asset_id", Integer, ForeignKey("assets.id"), primary_key=True),
)


class NewsArticle(Base):
    __tablename__ = "news_articles"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id"),
        Index("idx_news_articles_published", "published_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("news_sources.id"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    raw_sentiment: Mapped[NewsSentiment | None] = mapped_column(
        Enum(NewsSentiment, name="news_sentiment")
    )

    source: Mapped["NewsSource"] = relationship(back_populates="articles")
    assets: Mapped[list["Asset"]] = relationship(
        secondary=news_article_assets, back_populates="news_articles"
    )
    analyses: Mapped[list["NewsAnalysis"]] = relationship(back_populates="article")
