from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import NewsSentiment
from src.domain.enums.llm_model import LLMModel
from src.domain.value_objects.confidence import Confidence


class TradingSignal(BaseModel):
    """LLMが返す売買シグナルの構造化出力。LLMClient.completion() の response_format に渡す。"""

    sentiment: NewsSentiment = Field(description="ニュースから判断した価格動向（bullish / bearish / neutral）。")
    confidence: float = Field(ge=0.0, le=1.0, description="判断の確信度（0.0〜1.0）。戦略側が発注可否の閾値として参照する。")
    reasoning: str = Field(description="判断根拠の説明。デバッグおよびログ用途。")


class NewsAnalysisEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="分析結果の内部ID。")
    article_id: int = Field(description="分析対象ニュース記事のID。")
    strategy_run_id: int | None = Field(description="この分析をトリガーした戦略セッションのID。None の場合はバッチ分析など戦略外からの実行。")
    llm_model: str = Field(description="使用したLLMモデル名。コスト管理やモデル比較に使う。")
    sentiment: NewsSentiment = Field(description="LLMが判断したセンチメント。")
    confidence: Confidence = Field(description="LLMの確信度（0.0〜1.0）。Strategy側が発注フィルタに使う閾値。")
    reasoning: str = Field(description="LLMが出力した判断根拠。デバッグ・監査ログとして永続化する。")
    analyzed_at: datetime = Field(description="分析を実行した日時。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsAnalysisEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            article_id=obj.article_id,  # type: ignore[attr-defined]
            strategy_run_id=obj.strategy_run_id,  # type: ignore[attr-defined]
            llm_model=obj.llm_model,  # type: ignore[attr-defined]
            sentiment=NewsSentiment(obj.sentiment),  # type: ignore[attr-defined]
            confidence=Confidence(value=Decimal(str(obj.confidence))),  # type: ignore[attr-defined]
            reasoning=obj.reasoning,  # type: ignore[attr-defined]
            analyzed_at=obj.analyzed_at,  # type: ignore[attr-defined]
        )
