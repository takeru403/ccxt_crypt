from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import ContentType, FetchMethod, ImportanceLevel, MarketScope
from src.domain.value_objects.url import Url


class NormalizedNewsEntity(BaseModel):
    """Layer2: normalized_newsテーブルのエンティティ。

    canonical URL と content_hash で重複排除済み。
    戦略側が参照するのは Layer3(news_analysis)だが、
    LLM分析の入力元はこのエンティティ。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    raw_id: int = Field(description="元になったraw_newsのID。再解析時に生データへ遡れる。")
    source_name: str = Field(description="取得元の識別名。")
    fetch_method: FetchMethod = Field(description="取得手段。")

    # --- 時刻（必ず3つ全て保持する） ---
    source_published_at: datetime | None = Field(
        description="元記事の公開日時（ソースが言っている時刻）。ニュースの絶対的な鮮度判断に使う。"
    )
    ingested_at: datetime = Field(
        description="システムが取得した時刻。「いつ自分が知れたか」を示す。"
        "優位性の判断はこの時刻を基準にする。signal_serviceのwindow計算もこちらを使う。"
    )
    first_seen_at: datetime = Field(
        description="重複排除後、同一イベントを最初に観測した時刻。"
        "複数ソースが同一事件を報道している場合の実質的な初報時刻。"
    )

    # --- コンテンツ ---
    title: str = Field(description="記事タイトル。")
    summary: str | None = Field(description="リード文または本文要約。")
    canonical_url: Url = Field(description="トラッキングパラメータ除去後の正規化URL。")
    content_hash: str = Field(description="SHA256(title + canonical_url)。重複検出キー。")
    language: str = Field(description="ISO 639-1 言語コード。")

    # --- 分類 ---
    content_type: ContentType = Field(description="記事種別。")
    market_scope: MarketScope = Field(description="影響範囲の推定（取得時点のヒント）。LLMが再判定する。")
    importance_hint: ImportanceLevel = Field(description="重要度ヒント。LLM分析の優先キュー制御に使う。")

    # --- ソース提供メタ ---
    raw_sentiment: str | None = Field(description="ソースが付与したセンチメントラベル。非提供ならNone。")
    source_domain: str | None = Field(description="取得元ドメイン。例: 'coindesk.com'。")
    event_key: str | None = Field(
        description="同一イベントをまとめるキー。複数ソースが同じ事件を報道している場合に付与する。"
    )

    @classmethod
    def from_orm(cls, obj: object) -> NormalizedNewsEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            raw_id=obj.raw_id,  # type: ignore[attr-defined]
            source_name=obj.source_name,  # type: ignore[attr-defined]
            fetch_method=obj.fetch_method,  # type: ignore[attr-defined]
            source_published_at=obj.source_published_at,  # type: ignore[attr-defined]
            ingested_at=obj.ingested_at,  # type: ignore[attr-defined]
            first_seen_at=obj.first_seen_at,  # type: ignore[attr-defined]
            title=obj.title,  # type: ignore[attr-defined]
            summary=obj.summary,  # type: ignore[attr-defined]
            canonical_url=Url(value=obj.canonical_url),  # type: ignore[attr-defined]
            content_hash=obj.content_hash,  # type: ignore[attr-defined]
            language=obj.language,  # type: ignore[attr-defined]
            content_type=obj.content_type,  # type: ignore[attr-defined]
            market_scope=obj.market_scope,  # type: ignore[attr-defined]
            importance_hint=obj.importance_hint,  # type: ignore[attr-defined]
            raw_sentiment=obj.raw_sentiment,  # type: ignore[attr-defined]
            source_domain=obj.source_domain,  # type: ignore[attr-defined]
            event_key=obj.event_key,  # type: ignore[attr-defined]
        )
