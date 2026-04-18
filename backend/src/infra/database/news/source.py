from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.domain.enums.news import NewsSourceType
from ..base import Base

if TYPE_CHECKING:
    from .article import NewsArticle


class NewsSource(Base):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    source_type: Mapped[NewsSourceType] = mapped_column(
        Enum(NewsSourceType, name="news_source_type"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    articles: Mapped[list["NewsArticle"]] = relationship(back_populates="source")
