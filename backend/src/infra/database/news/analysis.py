from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import EventType, MarketScope, NewsDirection, NewsNovelty

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from ..trading.strategy import StrategyRun
    from .normalized_news import NormalizedNews
    from .price_impact import NewsPriceImpact


class NewsAnalysis(Base):
    __tablename__ = "news_analysis"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    news_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("normalized_news.id"), nullable=False)
    strategy_run_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("strategy_runs.id"))
    llm_model: Mapped[str] = mapped_column(String(60), nullable=False)

    # 4軸分析
    direction: Mapped[NewsDirection] = mapped_column(pg_enum(NewsDirection, "news_direction"), nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False)
    novelty: Mapped[NewsNovelty] = mapped_column(
        pg_enum(NewsNovelty, "news_novelty"), nullable=False, server_default="normal"
    )
    market_scope: Mapped[MarketScope] = mapped_column(pg_enum(MarketScope, "market_scope"), nullable=False)
    event_type: Mapped[EventType] = mapped_column(
        pg_enum(EventType, "event_type"), nullable=False, server_default="none"
    )

    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    news: Mapped["NormalizedNews"] = relationship(back_populates="analyses")
    strategy_run: Mapped["StrategyRun | None"] = relationship(back_populates="news_analyses")
    price_impact: Mapped["NewsPriceImpact | None"] = relationship(back_populates="news_analysis")
