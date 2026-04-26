from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import ContentType, FetchMethod, ImportanceLevel, MarketScope
from src.domain.value_objects.url import Url


class RawNewsItem(BaseModel):
    """NewsFetcher.fetch() が返す生ニュースDTO。

    取得手段（RSS / API / Playwright / Maxun）を差し替えても
    後続の保存・分析パイプラインが変わらないようにする唯一の出口。
    DBへの保存前の一時的なデータ構造。
    """

    # --- 識別 ---
    source_name: str = Field(description="取得元の識別名。例: 'CoinTelegraph RSS', 'CryptoPanic API'。")
    fetch_method: FetchMethod = Field(description="取得手段。rss / api / playwright / maxun のいずれか。")
    external_id: str | None = Field(description="ソース固有ID。Noneの場合はcanonical_urlをキーとして重複排除する。")

    # --- コンテンツ ---
    title: str = Field(description="記事タイトル。LLMプロンプトの主要入力。")
    summary: str | None = Field(description="リード文または本文要約。タイトルだけでは文脈が不足する場合にLLMへ渡す。")
    url: Url = Field(description="記事の生URL（正規化前）。canonical_urlへの変換はRepository側で行う。")
    source_published_at: datetime | None = Field(
        description="元記事の公開日時（ソースが提供する時刻）。ingested_atと必ず区別する。"
    )

    # --- メタ ---
    language: str = Field(default="en", description="ISO 639-1 言語コード。LLMプロンプトの言語切り替えに使う。")
    content_type: ContentType = Field(default=ContentType.ARTICLE, description="記事種別。戦略側の重み付けに使う。")
    market_scope: MarketScope = Field(
        default=MarketScope.SINGLE_ASSET, description="影響範囲の推定。取得時点でのヒント。LLMが再判定する。"
    )
    raw_sentiment: str | None = Field(
        default=None,
        description="ソースが付与したセンチメントラベル。CryptoPanicの'bullish'/'bearish'など。ソース非提供ならNone。",
    )
    symbols: list[str] = Field(
        default_factory=list,
        description="関連銘柄シンボルのリスト。CryptoPanicはcurrenciesフィールドで得られる。RSSは正規表現抽出。",
    )
    importance_hint: ImportanceLevel = Field(
        default=ImportanceLevel.NORMAL,
        description="重要度ヒント。CryptoPanicのvotes数などから推定。LLM分析の優先キュー制御に使う。",
    )

    # --- 生ペイロード ---
    raw_payload: dict = Field(
        description="取得した生JSON/XMLをdictとして保持。Layer1(raw_news)への保存に使う。再解析の起点になる。"
    )


class RawNewsEntity(BaseModel):
    """Layer1: raw_newsテーブルのエンティティ。生データを捨てずに保持する層。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    source_name: str = Field(description="取得元の識別名。")
    fetch_method: FetchMethod = Field(description="取得手段。")
    external_id: str | None = Field(description="ソース固有ID。重複排除キー。")
    raw_payload: dict = Field(description="取得した生データ。プロンプト変更・モデル切り替えによる再分析の起点。")
    ingested_at: datetime = Field(description="システムが取得した時刻。source_published_atとは別に必ず保持する。")

    @classmethod
    def from_orm(cls, obj: object) -> RawNewsEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            source_name=obj.source_name,  # type: ignore[attr-defined]
            fetch_method=obj.fetch_method,  # type: ignore[attr-defined]
            external_id=obj.external_id,  # type: ignore[attr-defined]
            raw_payload=obj.raw_payload,  # type: ignore[attr-defined]
            ingested_at=obj.ingested_at,  # type: ignore[attr-defined]
        )
