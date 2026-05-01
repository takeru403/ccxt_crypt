"""LPPLS バブル検知戦略。

StrategyContext から価格データを取り出し LpplsService でフィットして
バブル確信度をシグナルとして返す。

params キー:
  asset_ids   : list[int]  シグナルを生成するアセットIDのリスト
  timeframe   : str        使用する時間軸 (例: "1d")
  window_days : int        フィッティングに使うローソク足の本数 (デフォルト 252)
  short_threshold  : float バブル確信度がこの値を超えたら SHORT (デフォルト 0.7)
  long_threshold   : float バブル確信度がこの値を下回ったら LONG (デフォルト 0.3)
"""

import math

import numpy as np

from src.domain.enums.strategy import SignalDirection, StrategyType
from src.domain.exceptions import InsufficientOHLCVDataError, InvalidStrategyParameterError
from src.domain.services.lppls import LpplsService
from src.domain.value_objects.signal_result import AssetSignal, SignalResult
from src.domain.value_objects.strategy_context import StrategyContext

_DEFAULT_WINDOW = 252
_DEFAULT_SHORT_TH = 0.7
_DEFAULT_LONG_TH = 0.3


class LpplsStrategy:
    """LPPLSモデルでバブルを検知し SHORT/LONG/NEUTRAL シグナルを生成する戦略。"""

    strategy_type = StrategyType.LPPLS

    def __init__(self, service: LpplsService) -> None:
        self._svc = service

    # ------------------------------------------------------------------

    def validate(self, context: StrategyContext) -> None:
        asset_ids: list[int] = context.params.get("asset_ids", [])
        if not asset_ids:
            raise InvalidStrategyParameterError("asset_ids", "params に 'asset_ids' が必要です")
        window: int = context.params.get("window_days", _DEFAULT_WINDOW)
        for aid in asset_ids:
            candles = context.ohlcv_by_asset.get(aid, [])
            if len(candles) < window:
                raise InsufficientOHLCVDataError(
                    asset_id=aid,
                    required=window,
                    actual=len(candles),
                )

    def compute(self, context: StrategyContext) -> SignalResult:
        asset_ids: list[int] = context.params["asset_ids"]
        window: int = context.params.get("window_days", _DEFAULT_WINDOW)
        short_th: float = context.params.get("short_threshold", _DEFAULT_SHORT_TH)
        long_th: float = context.params.get("long_threshold", _DEFAULT_LONG_TH)

        signals: list[AssetSignal] = []
        for aid in asset_ids:
            candles = context.ohlcv_by_asset[aid][-window:]
            times = np.arange(len(candles), dtype=float)
            prices = np.array([float(c.close.value) for c in candles])

            result = self._svc.fit(times, prices)
            confidence = self._to_confidence(result.residual, result.is_bubble)
            direction = self._to_direction(confidence, short_th, long_th)
            weight = self._to_weight(direction)

            signals.append(
                AssetSignal(
                    asset_id=aid,
                    score=confidence,
                    direction=direction,
                    weight=weight,
                    confidence=confidence,
                    raw={
                        "tc": result.tc,
                        "m": result.m,
                        "omega": result.omega,
                        "phi": result.phi,
                        "B": result.B,
                        "residual": result.residual,
                        "is_bubble": result.is_bubble,
                    },
                )
            )

        return SignalResult(
            strategy_type=self.strategy_type,
            reference_date=context.reference_date,
            signals=tuple(signals),
            metadata={"window_days": window, "short_threshold": short_th, "long_threshold": long_th},
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _to_confidence(residual: float, is_bubble: bool) -> float:
        """残差からバブル確信度 [0, 1] を算出する。

        残差が小さくバブル形状であるほど 1 に近づく。
        is_bubble=False の場合は確信度を 0 に抑える。
        """
        if not is_bubble:
            return 0.0
        # 残差をシグモイドで圧縮: residual=0 → 1.0, residual=大 → 0.0
        raw = 1.0 / (1.0 + math.exp(residual - 1.0))
        return float(min(max(raw, 0.0), 1.0))

    @staticmethod
    def _to_direction(confidence: float, short_th: float, long_th: float) -> SignalDirection:
        if confidence >= short_th:
            return SignalDirection.SHORT  # バブル崩壊リスクが高い → 売り
        if confidence <= long_th:
            return SignalDirection.LONG  # バブル兆候なし → 買い
        return SignalDirection.NEUTRAL

    @staticmethod
    def _to_weight(direction: SignalDirection) -> float:
        return {
            SignalDirection.LONG: 1.0,
            SignalDirection.SHORT: -1.0,
            SignalDirection.NEUTRAL: 0.0,
        }[direction]
