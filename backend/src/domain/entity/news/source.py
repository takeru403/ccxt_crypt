from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import FetchMethod, SourceCategory


class NewsSourceEntity(BaseModel):
    """news_sources テーブルのエンティティ。

    ニュースソースごとの信頼性スコアと平均インパクトレイテンシを管理する。
    credibility は 0.0〜1.0 で、LLM の confidence 補正係数として使う。
    avg_impact_latency_sec は「記事公開から市場が反応するまでの平均秒数」。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    name: str = Field(description="ソース識別名。例: 'CoinDesk', 'Reuters Crypto'。")
    base_url: str = Field(description="ソースのベースURL。例: 'https://coindesk.com'。")
    category: SourceCategory = Field(description="ソースカテゴリ。信頼性・速報性の傾向分類。")
    credibility: float = Field(
        description="信頼性スコア（0.0〜1.0）。LLM confidence の補正係数として使う。"
        "高いほど市場インパクトが大きい傾向のあるソース。"
    )
    avg_impact_latency_sec: int | None = Field(
        default=None,
        description="記事公開から市場反応までの平均秒数。news_price_impact の蓄積で自動更新する。",
    )
    created_at: datetime = Field(description="レコード作成日時。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsSourceEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            base_url=obj.base_url,  # type: ignore[attr-defined]
            category=obj.category,  # type: ignore[attr-defined]
            credibility=float(obj.credibility),  # type: ignore[attr-defined]
            avg_impact_latency_sec=obj.avg_impact_latency_sec,  # type: ignore[attr-defined]
            created_at=obj.created_at,  # type: ignore[attr-defined]
        )


class ScraperConfigEntity(BaseModel):
    """scraper_configs テーブルのエンティティ。

    Maxun ロボットの設定をDBで管理する。
    コード変更なしにスクレイパーを追加・変更できるようにする。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    source_id: int = Field(description="紐付く news_sources のID。")
    source_name: str = Field(description="ソース識別名（JOINなしで参照できるよう冗長保持）。")
    fetch_method: FetchMethod = Field(
        default=FetchMethod.MAXUN,
        description="取得手段。RSS / MAXUN などを指定する。SyncNewsUseCase でフェッチャー選択に使う。",
    )
    robot_id: str | None = Field(
        default=None,
        description="Maxun側のロボットID。register-scraperコマンドで登録後に設定される。",
    )
    target_url: str = Field(description="スクレイプ対象のURL。")
    schedule: dict = Field(
        default_factory=dict,
        description="Maxunスケジュール設定のJSONB。例: {'runEvery': 15, 'runEveryUnit': 'MINUTES'}。",
    )
    field_mapping: dict = Field(
        default_factory=dict,
        description="Maxunの出力フィールド → RawNewsItemフィールドのマッピングJSONB。"
        "例: {'title': 'headline', 'url': 'link'}。",
    )
    is_active: bool = Field(default=True, description="有効フラグ。Falseのスクレイパーはsync-newsでスキップする。")
    last_run_at: datetime | None = Field(default=None, description="最終実行時刻。")
    created_at: datetime = Field(description="レコード作成日時。")

    @classmethod
    def from_orm(cls, obj: object) -> ScraperConfigEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            source_id=obj.source_id,  # type: ignore[attr-defined]
            source_name=obj.source_name,  # type: ignore[attr-defined]
            fetch_method=FetchMethod(obj.fetch_method) if obj.fetch_method else FetchMethod.MAXUN,  # type: ignore[attr-defined]
            robot_id=obj.robot_id,  # type: ignore[attr-defined]
            target_url=obj.target_url,  # type: ignore[attr-defined]
            schedule=obj.schedule or {},  # type: ignore[attr-defined]
            field_mapping=obj.field_mapping or {},  # type: ignore[attr-defined]
            is_active=obj.is_active,  # type: ignore[attr-defined]
            last_run_at=obj.last_run_at,  # type: ignore[attr-defined]
            created_at=obj.created_at,  # type: ignore[attr-defined]
        )
