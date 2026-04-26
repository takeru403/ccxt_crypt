from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import EventType, MarketScope, NewsDirection, NewsNovelty
from src.domain.value_objects.confidence import Confidence


class TradingSignal(BaseModel):
    """LLMが返す売買シグナルの構造化出力。LLMClient.completion() の response_format に渡す。

    旧設計から以下を変更:
    - sentiment → direction に改名
    - novelty / market_scope / event_type を追加
    """

    direction: NewsDirection = Field(description="ニュースから判断した価格方向性（bullish / bearish / neutral）。")
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="判断の確信度（0.0〜1.0）。戦略側が発注可否の閾値として参照する。",
    )
    novelty: NewsNovelty = Field(
        description="ニュースの新規性。low=焼き直し記事、high=初報・市場未織り込み。"
        "novelty が低い記事は direction=bullish でも価格インパクトが小さい。",
    )
    market_scope: MarketScope = Field(
        description="影響範囲。LLMが再判定した値。取得時点の importance_hint より精度が高い。",
    )
    event_type: EventType = Field(
        default=EventType.NONE,
        description="イベント種別。hack_exploit / regulation など CRITICAL イベントは即時発注制御に使う。",
    )
    reasoning: str = Field(description="判断根拠の説明。デバッグおよび監査ログ用途。")


class NewsAnalysisEntity(BaseModel):
    """Layer3: news_analysis テーブルのエンティティ。LLMによる解釈結果。

    戦略（signal_service）が参照するのはこのエンティティ。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    news_id: int = Field(description="分析対象の normalized_news のID。旧 article_id から変更。")
    strategy_run_id: int | None = Field(
        description="戦略ループからの呼び出し時の strategy_run ID。バッチ分析では None。"
    )
    llm_model: str = Field(description="使用したLLMモデル名。コスト管理・モデル比較に使う。")

    # --- 4軸分析 ---
    direction: NewsDirection = Field(description="LLMが判断した価格方向性。")
    confidence: Confidence = Field(description="確信度（0.0〜1.0）。Strategy側が発注フィルタ閾値に使う。")
    novelty: NewsNovelty = Field(description="新規性。低ければ市場に織り込み済みとして重みを下げる。")
    market_scope: MarketScope = Field(description="影響範囲。LLMが再判定した値。")
    event_type: EventType = Field(description="イベント種別。CRITICAL イベントの即時対応トリガーに使う。")

    reasoning: str = Field(description="LLMが出力した判断根拠。監査ログとして永続化する。")
    analyzed_at: datetime = Field(description="分析を実行した日時。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsAnalysisEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            news_id=obj.news_id,  # type: ignore[attr-defined]
            strategy_run_id=obj.strategy_run_id,  # type: ignore[attr-defined]
            llm_model=obj.llm_model,  # type: ignore[attr-defined]
            direction=NewsDirection(obj.direction),  # type: ignore[attr-defined]
            confidence=Confidence(value=Decimal(str(obj.confidence))),  # type: ignore[attr-defined]
            novelty=NewsNovelty(obj.novelty),  # type: ignore[attr-defined]
            market_scope=MarketScope(obj.market_scope),  # type: ignore[attr-defined]
            event_type=EventType(obj.event_type),  # type: ignore[attr-defined]
            reasoning=obj.reasoning,  # type: ignore[attr-defined]
            analyzed_at=obj.analyzed_at,  # type: ignore[attr-defined]
        )
