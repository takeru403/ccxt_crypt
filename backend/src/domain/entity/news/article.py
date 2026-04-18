from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import NewsSentiment
from src.domain.value_objects.url import Url


class RawNewsItem(BaseModel):
    """フェッチャーが取得した生のニュースアイテム。DBへの保存前の一時的なデータ構造。"""

    source_name: str = Field(description="取得元ソース名。NewsSourceEntity.name と対応する。")
    external_id: str | None = Field(description="ソース固有の記事ID。重複排除に使う。None の場合は URL をキーとして使う。")
    title: str = Field(description="記事タイトル。LLMへのプロンプトに使う主要テキスト。")
    summary: str | None = Field(description="リード文または本文要約。タイトルだけでは文脈が足りない場合にLLMへ渡す。")
    url: Url = Field(description="記事のURL。重複排除のフォールバックキー。")
    published_at: datetime | None = Field(description="記事の公開日時。None の場合は取得日時で代替する。")
    raw_sentiment: str | None = Field(description="ソース側が付与したセンチメントラベル（例: CryptoPanicの'bullish'）。LLM分析前の一次情報として保持する。")
    symbols: list[str] = Field(default_factory=list, description="関連する銘柄シンボルのリスト（例: ['BTC', 'ETH']）。assetsテーブルとの紐付けに使う。")


class NewsArticleEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="ニュース記事の内部ID。")
    source_id: int = Field(description="取得元ニュースソースのID。")
    external_id: str | None = Field(description="ソース固有の記事ID。重複排除キー。")
    title: str = Field(description="記事タイトル。")
    summary: str | None = Field(description="リード文または本文要約。")
    url: Url = Field(description="記事のURL。")
    published_at: datetime | None = Field(description="記事の公開日時。")
    fetched_at: datetime = Field(description="システムが記事を取得した日時。取得遅延の計測やウィンドウ絞り込みに使う。")
    raw_sentiment: NewsSentiment | None = Field(description="ソース側が付与したセンチメント。None はソースが提供しなかったことを示す。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsArticleEntity:
        raw = obj.raw_sentiment  # type: ignore[attr-defined]
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            source_id=obj.source_id,  # type: ignore[attr-defined]
            external_id=obj.external_id,  # type: ignore[attr-defined]
            title=obj.title,  # type: ignore[attr-defined]
            summary=obj.summary,  # type: ignore[attr-defined]
            url=Url(value=obj.url),  # type: ignore[attr-defined]
            published_at=obj.published_at,  # type: ignore[attr-defined]
            fetched_at=obj.fetched_at,  # type: ignore[attr-defined]
            raw_sentiment=NewsSentiment(raw) if raw else None,
        )
