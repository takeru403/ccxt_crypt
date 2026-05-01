from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, Numeric, func
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import ImpactDirection

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from ..trading.asset import Asset
    from .analysis import NewsAnalysis


class NewsPriceImpact(Base):
    __tablename__ = "news_price_impact"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    news_analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("news_analysis.id"), nullable=False, unique=True
    )
    asset_id: Mapped[int] = mapped_column(Integer, ForeignKey("assets.id"), nullable=False)

    # ニュース時点の価格
    price_at_news: Mapped[float] = mapped_column(Numeric(20, 8), nullable=False)

    # 事後価格（段階的に埋まる）
    price_1h_after: Mapped[float | None] = mapped_column(Numeric(20, 8))
    price_4h_after: Mapped[float | None] = mapped_column(Numeric(20, 8))
    price_24h_after: Mapped[float | None] = mapped_column(Numeric(20, 8))

    # 検証結果
    actual_direction: Mapped[ImpactDirection | None] = mapped_column(pg_enum(ImpactDirection, "impact_direction"))
    prediction_correct: Mapped[bool | None] = mapped_column(Boolean)

    measured_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    news_analysis: Mapped["NewsAnalysis"] = relationship(back_populates="price_impact")
    asset: Mapped["Asset"] = relationship()
