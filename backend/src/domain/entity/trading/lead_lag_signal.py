"""
リードラグシグナルエンティティ。

将来の `lead_lag_signals` DB テーブルに対応する。
1レコード = 1日本セクター × 1シグナル日。
同じ計算バッチで生成されたレコードは同じ strategy_run_id を持つ。
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class LeadLagSignalEntity(BaseModel):
    """lead_lag_signals テーブルのエンティティ。

    シグナル日 t に計算し、日本市場の翌営業日 t+1 の
    Open-to-Close リターンを予測するために使う。

    同じシグナル日の全日本セクターは同じ strategy_run_id で紐付けられる。
    UseCase はシグナル計算後、セクターごとに本エンティティを生成して永続化する。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="内部ID。")
    signal_date: date = Field(
        description=(
            "シグナル生成日 t。"
            "この日の米国 Close-to-Close リターンから生成したシグナルで、"
            "翌営業日 t+1 の日本セクターに投資する。"
        )
    )
    jp_asset_id: int = Field(description="予測対象の日本セクターアセットID。")
    signal_score: float = Field(
        description=("シグナルスコア z_{J,t+1}。値が大きいほど翌日の Open-to-Close リターンが高いと予測される。")
    )
    weight: float = Field(
        description=("ポートフォリオウェイト。上位 q 割は +1/n_long、下位 q 割は -1/n_short、それ以外は 0。")
    )
    factor_scores: list[float] = Field(
        description=(
            "共通因子スコア f_t = V_{U,t}^{(K)T} z_{U,t}。K 次元ベクトル。同じシグナル日の全レコードで共通の値を持つ。"
        )
    )
    window_days: int = Field(description="推定ウィンドウ長 L。")
    n_factors: int = Field(description="使用した因子数 K。")
    regularization: float = Field(description="正則化強度 λ。")
    is_long: bool = Field(description="True の場合、このセクターをロングするポートフォリオに含まれる。")
    is_short: bool = Field(description="True の場合、このセクターをショートするポートフォリオに含まれる。")
    computed_at: datetime = Field(description="計算実行時刻。")
    strategy_run_id: int | None = Field(
        default=None,
        description=("紐付く戦略実行ID。同じシグナル日・同じ設定の全セクターは同じ ID を持つ。"),
    )

    @classmethod
    def from_orm(cls, obj: object) -> LeadLagSignalEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            signal_date=obj.signal_date,  # type: ignore[attr-defined]
            jp_asset_id=obj.jp_asset_id,  # type: ignore[attr-defined]
            signal_score=float(obj.signal_score),  # type: ignore[attr-defined]
            weight=float(obj.weight),  # type: ignore[attr-defined]
            factor_scores=list(obj.factor_scores),  # type: ignore[attr-defined]
            window_days=obj.window_days,  # type: ignore[attr-defined]
            n_factors=obj.n_factors,  # type: ignore[attr-defined]
            regularization=float(obj.regularization),  # type: ignore[attr-defined]
            is_long=obj.is_long,  # type: ignore[attr-defined]
            is_short=obj.is_short,  # type: ignore[attr-defined]
            computed_at=obj.computed_at,  # type: ignore[attr-defined]
            strategy_run_id=obj.strategy_run_id,  # type: ignore[attr-defined]
        )
