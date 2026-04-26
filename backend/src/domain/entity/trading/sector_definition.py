from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SectorDefinitionEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="セクター定義の内部ID。")
    classification: str = Field(description="分類体系名 (例: TOPIX17, GICS11)。")
    sector_code: str = Field(description="分類体系内のセクターコード (例: 1617, XLB)。")
    sector_name_ja: str | None = Field(default=None, description="セクター名（日本語）。")
    sector_name_en: str | None = Field(default=None, description="セクター名（英語）。")
    is_cyclical: bool | None = Field(
        default=None,
        description="True=シクリカル / False=ディフェンシブ / None=未分類。",
    )
