"""リスク管理設定を保持する値オブジェクト。"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator


class RiskConfig(BaseModel):
    """トレードごとのリスク管理パラメータ。

    Attributes:
        max_position_pct:   資金の最大何%をポジションに使うか (0.0–1.0)。
                            例: 0.1 = 空き残高の 10% で購入数量を決める。
        stop_loss_pct:      エントリー価格から何%下落(LONG) / 上昇(SHORT)
                            したら損切りするか (0.0–1.0)。
                            例: 0.02 = 2% の損切りライン。0.0 は無効。
        take_profit_pct:    エントリー価格から何%上昇(LONG) / 下落(SHORT)
                            したら利確するか (0.0–1.0)。
                            例: 0.04 = 4% の利確ライン。0.0 は無効。
        max_drawdown_pct:   ループ開始時の資金から何%ドローダウンしたら
                            自動停止するか (0.0–1.0)。
                            例: 0.15 = 15%。0.0 は無効。
        min_order_amount:   最小注文数量。ポジションサイズがこれを下回る場合は
                            注文を発行しない。
    """

    model_config = ConfigDict(frozen=True)

    max_position_pct: float = 0.1
    stop_loss_pct: float = 0.02
    take_profit_pct: float = 0.04
    max_drawdown_pct: float = 0.15
    min_order_amount: Decimal = Decimal("0.001")

    @field_validator("max_position_pct")
    @classmethod
    def _validate_max_position_pct(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"max_position_pct は 0〜1 の範囲で設定してください: {v}")
        return v

    @field_validator("stop_loss_pct")
    @classmethod
    def _validate_stop_loss_pct(cls, v: float) -> float:
        if not 0.0 <= v < 1.0:
            raise ValueError(f"stop_loss_pct は 0〜1 未満で設定してください: {v}")
        return v

    @field_validator("take_profit_pct")
    @classmethod
    def _validate_take_profit_pct(cls, v: float) -> float:
        if not 0.0 <= v < 1.0:
            raise ValueError(f"take_profit_pct は 0〜1 未満で設定してください: {v}")
        return v

    @field_validator("max_drawdown_pct")
    @classmethod
    def _validate_max_drawdown_pct(cls, v: float) -> float:
        if not 0.0 <= v < 1.0:
            raise ValueError(f"max_drawdown_pct は 0〜1 未満で設定してください: {v}")
        return v
