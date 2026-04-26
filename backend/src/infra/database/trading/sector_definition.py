from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base

if TYPE_CHECKING:
    from .asset import Asset


class SectorDefinition(Base):
    """セクター定義マスタ。

    TOPIX-17 や GICS-11 などの分類体系ごとにセクターを管理する。
    is_cyclical は日米業種リードラグ戦略で使うシクリカル/ディフェンシブ区分。
    """

    __tablename__ = "sector_definitions"
    __table_args__ = (UniqueConstraint("classification", "sector_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    classification: Mapped[str] = mapped_column(String(20), nullable=False, comment="分類体系名 (例: TOPIX17, GICS11)")
    sector_code: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="分類体系内のセクターコード (例: 1617, XLB)"
    )
    sector_name_ja: Mapped[str | None] = mapped_column(Text, comment="セクター名（日本語）")
    sector_name_en: Mapped[str | None] = mapped_column(Text, comment="セクター名（英語）")
    is_cyclical: Mapped[bool | None] = mapped_column(
        Boolean, comment="True=シクリカル / False=ディフェンシブ / None=未分類"
    )

    assets: Mapped[list["Asset"]] = relationship(back_populates="sector")
