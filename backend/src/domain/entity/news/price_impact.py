from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.news import ImpactDirection


class NewsPriceImpactEntity(BaseModel):
    """news_price_impact テーブルのエンティティ。

    LLM予測と実際の価格変動を紐付けて事後検証する層。
    このデータを蓄積することで:
    - LLMモデル・プロンプトの精度評価
    - ソース別の信頼性スコア自動更新
    - 将来的な予測補正モデルの学習データ
    に活用できる。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    news_analysis_id: int = Field(description="対象の news_analysis のID。")
    asset_id: int = Field(description="測定対象のアセットID。")

    # --- ニュース時点の価格 ---
    price_at_news: Decimal = Field(description="ニュース取得時点（ingested_at）の終値。")

    # --- 事後価格（段階的に埋まる）---
    price_1h_after: Decimal | None = Field(default=None, description="1時間後の終値。")
    price_4h_after: Decimal | None = Field(default=None, description="4時間後の終値。")
    price_24h_after: Decimal | None = Field(default=None, description="24時間後の終値。")

    # --- 検証結果 ---
    actual_direction: ImpactDirection | None = Field(
        default=None,
        description="実際の価格変動方向。price_24h_after が埋まった時点で設定する。"
        "閾値: |変動率| > 0.5% → up/down、以下 → flat。",
    )
    prediction_correct: bool | None = Field(
        default=None,
        description="LLM予測（direction）と actual_direction が一致したか。"
        "neutral予測は常に False として扱う（予測放棄として）。",
    )
    measured_at: datetime = Field(description="レコード作成時刻（ニュース取得直後に作成する）。")

    @classmethod
    def from_orm(cls, obj: object) -> NewsPriceImpactEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            news_analysis_id=obj.news_analysis_id,  # type: ignore[attr-defined]
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            price_at_news=Decimal(str(obj.price_at_news)),  # type: ignore[attr-defined]
            price_1h_after=Decimal(str(obj.price_1h_after)) if obj.price_1h_after is not None else None,  # type: ignore[attr-defined]
            price_4h_after=Decimal(str(obj.price_4h_after)) if obj.price_4h_after is not None else None,  # type: ignore[attr-defined]
            price_24h_after=Decimal(str(obj.price_24h_after)) if obj.price_24h_after is not None else None,  # type: ignore[attr-defined]
            actual_direction=ImpactDirection(obj.actual_direction) if obj.actual_direction else None,  # type: ignore[attr-defined]
            prediction_correct=obj.prediction_correct,  # type: ignore[attr-defined]
            measured_at=obj.measured_at,  # type: ignore[attr-defined]
        )
