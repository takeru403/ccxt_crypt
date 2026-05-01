from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import FetchMethod, SourceCategory

from ..base import Base
from ..pg_enum import pg_enum

if TYPE_CHECKING:
    from .raw_news import RawNews


class NewsSource(Base):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[SourceCategory] = mapped_column(pg_enum(SourceCategory, "source_category"), nullable=False)
    credibility: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, server_default="0.5")
    avg_impact_latency_sec: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    scraper_configs: Mapped[list["ScraperConfig"]] = relationship(back_populates="source")
    raw_news: Mapped[list["RawNews"]] = relationship(back_populates="source")


class ScraperConfig(Base):
    __tablename__ = "scraper_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, ForeignKey("news_sources.id"), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    fetch_method: Mapped[str] = mapped_column(String(20), nullable=False, server_default="maxun")
    robot_id: Mapped[str | None] = mapped_column(String(100))
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    schedule: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    field_mapping: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    last_run_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    source: Mapped["NewsSource"] = relationship(back_populates="scraper_configs")
