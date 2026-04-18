from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import NewsSourceType
from src.domain.value_objects.url import Url


class NewsSourceEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="ニュースソースの内部ID。")
    name: str = Field(description="ソースの識別名（例: 'CoinDesk RSS', 'CryptoPanic API'）。ログや管理画面で参照する。")
    source_type: NewsSourceType = Field(description="取得方式。rss / api / scraping のいずれか。フェッチャーの選択ロジックで参照する。")
    url: Url = Field(description="フィードエンドポイントまたはスクレイピング対象URL。")
    is_active: bool = Field(description="取得を有効にするかどうか。誤動作したソースを無効化する際に使う。")
    created_at: datetime = Field(description="ソース登録日時。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsSourceEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            source_type=obj.source_type,  # type: ignore[attr-defined]
            url=Url(value=obj.url),  # type: ignore[attr-defined]
            is_active=obj.is_active,  # type: ignore[attr-defined]
            created_at=obj.created_at,  # type: ignore[attr-defined]
        )
