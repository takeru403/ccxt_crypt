from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Enum, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import NewsSentiment
from ..base import Base

if TYPE_CHECKING:
    from ..trading.strategy import StrategyRun
    from .article import NewsArticle


class NewsAnalysis(Base):
    __tablename__ = "news_analysis"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("news_articles.id"), nullable=False
    )
    strategy_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("strategy_runs.id")
    )
    llm_model: Mapped[str] = mapped_column(String(60), nullable=False)
    sentiment: Mapped[NewsSentiment] = mapped_column(
        Enum(NewsSentiment, name="news_sentiment"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())

    article: Mapped["NewsArticle"] = relationship(back_populates="analyses")
    strategy_run: Mapped["StrategyRun | None"] = relationship(back_populates="news_analyses")
