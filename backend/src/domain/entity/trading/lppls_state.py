from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.value_objects.timeframe import Timeframe


class LpplsStateEntity(BaseModel):
    """lppls_states テーブルのエンティティ。

    feature_service が1〜5分足確定ごとに計算・保存する。
    signal_service はこのエンティティを「読むだけ」にすることで
    重い最適化処理を発注パスから切り離す。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    asset_id: int = Field(description="対象アセットのID。")
    timeframe: Timeframe = Field(description="計算に使った足の時間軸。")
    computed_at: datetime = Field(description="計算実行時刻。最新のレコードを取得する際のソートキー。")
    window_start: datetime = Field(description="LPPLSフィッティング窓の開始時刻。")
    window_end: datetime = Field(description="LPPLSフィッティング窓の終端時刻（≒現在の足）。")

    # --- フィッティング結果 ---
    bubble_confidence: float | None = Field(
        description="バブル確信度（0.0〜1.0）。"
        "0.7超で順張り継続の条件として使い、0.9超かつtc_estimate近接で撤退警戒に切り替える。"
    )
    tc_estimate: datetime | None = Field(
        description="推定臨界時刻（バブル崩壊の推定タイミング）。現在時刻との差がX時間以内なら撤退準備を開始する。"
    )
    oscillation_phase: float | None = Field(description="振動位相パラメータ（φ）。臨界点接近の細かな判断に使う。")
    fit_residual: float | None = Field(
        description="フィッティング残差。大きいほどLPPLSモデルへの適合が悪く、"
        "bubble_confidence の信頼性が低い。閾値以上なら is_valid=False にする。"
    )
    params: dict | None = Field(
        description="フィッティングパラメータ {A, B, C, m, omega, phi}。"
        "再現性のために保持する。バックテストや事後分析で正確な条件を復元できる。"
    )
    is_valid: bool = Field(
        description="最適化が収束したかどうか。False の場合は signal_service がこのレコードを無視する。"
    )

    @classmethod
    def from_orm(cls, obj: object) -> LpplsStateEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            timeframe=Timeframe(value=obj.timeframe),  # type: ignore[attr-defined]
            computed_at=obj.computed_at,  # type: ignore[attr-defined]
            window_start=obj.window_start,  # type: ignore[attr-defined]
            window_end=obj.window_end,  # type: ignore[attr-defined]
            bubble_confidence=obj.bubble_confidence,  # type: ignore[attr-defined]
            tc_estimate=obj.tc_estimate,  # type: ignore[attr-defined]
            oscillation_phase=obj.oscillation_phase,  # type: ignore[attr-defined]
            fit_residual=obj.fit_residual,  # type: ignore[attr-defined]
            params=obj.params,  # type: ignore[attr-defined]
            is_valid=obj.is_valid,  # type: ignore[attr-defined]
        )
