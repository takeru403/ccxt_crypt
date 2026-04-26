from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, computed_field

from src.domain.enums.strategy import SignalDirection, StrategyType


class AssetSignal(BaseModel):
    """1アセット分のシグナル。SignalResult が複数持つ。

    score / direction / weight / confidence はすべての戦略で共通の意味を持つ。
    戦略固有の生データは raw に格納し、後段で参照できるようにする。
    """

    model_config = ConfigDict(frozen=True)

    asset_id: int = Field(description="シグナル対象のアセットID。")
    score: float = Field(
        description=(
            "正規化済みシグナルスコア。"
            "値の大きさは戦略によって異なる (LPPLS: バブル確信度 0-1 / LeadLag: z スコア)。"
            "CompositeStrategy でスコアを平均する際の共通軸として使う。"
        )
    )
    direction: SignalDirection = Field(description="LONG / SHORT / NEUTRAL。ポートフォリオ構築の方向性。")
    weight: float = Field(
        description=(
            "ポートフォリオウェイト。合計が 0 になるよう L/S を等ウェイトにするか、スコア比例にするかは各戦略が決める。"
        )
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "シグナルの信頼度 0-1。"
            "LPPLS: フィット残差から算出 / LeadLag: シグナル分散から算出。"
            "CompositeStrategy でウェイト付き平均を取る際に使う。"
        ),
    )
    raw: dict = Field(
        default_factory=dict,
        description=(
            "戦略固有の生データ。"
            "LPPLS: {tc_estimate, m, omega, phi, B, residual} "
            "LeadLag: {factor_scores, z_score} など。"
        ),
    )


class SignalResult(BaseModel):
    """1回のシグナル計算の結果。TradingStrategy.compute() が返す。

    UseCase はこれを受け取り、永続化・発注判断・ログ出力などに使う。
    """

    model_config = ConfigDict(frozen=True)

    strategy_type: StrategyType = Field(description="シグナルを生成した戦略の種別。")
    reference_date: date = Field(description="シグナル生成の基準日。")
    signals: tuple[AssetSignal, ...] = Field(description="アセットごとのシグナル。asset_id でユニーク。")
    metadata: dict = Field(
        default_factory=dict,
        description="戦略レベルのメタ情報 (使用パラメータ、計算統計量など)。",
    )

    @computed_field
    @property
    def long_signals(self) -> tuple[AssetSignal, ...]:
        """LONG 方向のシグナルのみ返す。"""
        return tuple(s for s in self.signals if s.direction == SignalDirection.LONG)

    @computed_field
    @property
    def short_signals(self) -> tuple[AssetSignal, ...]:
        """SHORT 方向のシグナルのみ返す。"""
        return tuple(s for s in self.signals if s.direction == SignalDirection.SHORT)

    @computed_field
    @property
    def has_signal(self) -> bool:
        """LONG または SHORT のシグナルが1つ以上あれば True。"""
        return any(s.direction != SignalDirection.NEUTRAL for s in self.signals)

    @classmethod
    def neutral(
        cls,
        strategy_type: StrategyType,
        reference_date: date,
        asset_ids: list[int],
    ) -> SignalResult:
        """全アセットを NEUTRAL にした空シグナルを返す。CompositeStrategy のフォールバック用。"""
        return cls(
            strategy_type=strategy_type,
            reference_date=reference_date,
            signals=tuple(
                AssetSignal(
                    asset_id=aid,
                    score=0.0,
                    direction=SignalDirection.NEUTRAL,
                    weight=0.0,
                    confidence=0.0,
                )
                for aid in asset_ids
            ),
            metadata={"reason": "fallback_neutral"},
        )
