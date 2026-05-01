from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import FetchMethod

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from .normalized_news import NormalizedNews
    from .source import NewsSource


class RawNews(Base):
    __tablename__ = "raw_news"
    __table_args__ = (
        Index(
            "idx_raw_news_source_ext",
            "source_name",
            "external_id",
            unique=True,
            postgresql_where="external_id IS NOT NULL",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    fetch_method: Mapped[FetchMethod] = mapped_column(pg_enum(FetchMethod, "fetch_method"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    raw_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    source_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("news_sources.id"))

    normalized: Mapped["NormalizedNews | None"] = relationship(back_populates="raw")
    source: Mapped["NewsSource | None"] = relationship(back_populates="raw_news")
