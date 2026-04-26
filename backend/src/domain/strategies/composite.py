"""CompositeStrategy と SignalCombiner 群。

複数の TradingStrategy を組み合わせる際に使う。
現在提供する Combiner:
  - AverageScoreCombiner : 全戦略のスコアを信頼度加重平均する
  - FilterCombiner       : gate 戦略が条件を満たした場合のみ main 戦略を採用する
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from src.domain.enums.strategy import SignalDirection, StrategyType
from src.domain.ports.strategy import TradingStrategy
from src.domain.value_objects.signal_result import AssetSignal, SignalResult
from src.domain.value_objects.strategy_context import StrategyContext

# ------------------------------------------------------------------
# SignalCombiner Protocol
# ------------------------------------------------------------------


class SignalCombiner(Protocol):
    """複数の SignalResult を 1 つに合成するインターフェース。"""

    def combine(
        self,
        results: list[SignalResult],
        context: StrategyContext,
    ) -> SignalResult: ...


# ------------------------------------------------------------------
# AverageScoreCombiner
# ------------------------------------------------------------------


class AverageScoreCombiner:
    """全戦略のシグナルスコアを confidence 加重平均して 1 つの SignalResult にする。

    アンサンブル戦略向け。スコアの大小で LONG/SHORT を決める閾値を指定できる。
    """

    def __init__(
        self,
        long_threshold: float = 0.0,
        short_threshold: float = 0.0,
    ) -> None:
        """
        Parameters
        ----------
        long_threshold : float
            平均スコアがこの値より大きければ LONG。
        short_threshold : float
            平均スコアがこの値より小さければ SHORT。
            long_threshold <= short_threshold は使用不可。
        """
        self._long_th = long_threshold
        self._short_th = short_threshold

    def combine(
        self,
        results: list[SignalResult],
        context: StrategyContext,
    ) -> SignalResult:
        if not results:
            raise ValueError("results が空です。")

        ref_date = results[0].reference_date
        # 全結果に含まれる asset_id を収集
        all_ids: set[int] = set()
        for r in results:
            all_ids.update(s.asset_id for s in r.signals)

        signals: list[AssetSignal] = []
        for aid in sorted(all_ids):
            # このアセットのシグナルを全結果から集める
            asset_signals = [s for r in results for s in r.signals if s.asset_id == aid]
            avg_score, avg_confidence = self._weighted_avg(asset_signals)
            direction = self._direction(avg_score)
            weight = self._weight(direction, len(asset_signals))
            signals.append(
                AssetSignal(
                    asset_id=aid,
                    score=avg_score,
                    direction=direction,
                    weight=weight,
                    confidence=avg_confidence,
                    raw={"component_scores": [s.score for s in asset_signals]},
                )
            )

        return SignalResult(
            strategy_type=StrategyType.COMPOSITE,
            reference_date=ref_date,
            signals=tuple(signals),
            metadata={"combiner": "average", "n_strategies": len(results)},
        )

    @staticmethod
    def _weighted_avg(signals: list[AssetSignal]) -> tuple[float, float]:
        total_conf = sum(s.confidence for s in signals)
        if total_conf == 0:
            avg_score = sum(s.score for s in signals) / len(signals)
            avg_conf = 0.0
        else:
            avg_score = sum(s.score * s.confidence for s in signals) / total_conf
            avg_conf = total_conf / len(signals)
        return avg_score, avg_conf

    def _direction(self, score: float) -> SignalDirection:
        if score > self._long_th:
            return SignalDirection.LONG
        if score < self._short_th:
            return SignalDirection.SHORT
        return SignalDirection.NEUTRAL

    @staticmethod
    def _weight(direction: SignalDirection, n: int) -> float:
        if direction == SignalDirection.LONG:
            return 1.0 / n
        if direction == SignalDirection.SHORT:
            return -1.0 / n
        return 0.0


# ------------------------------------------------------------------
# FilterCombiner
# ------------------------------------------------------------------


class FilterCombiner:
    """gate 戦略の結果が条件を満たした場合のみ main 戦略を採用する。

    例: LPPLS がバブルを検知していない場合のみ LeadLag のシグナルを使う。

      combiner = FilterCombiner(
          gate_index=0,
          gate_fn=lambda r: not r.has_signal,  # バブル未検知
          main_index=1,
      )
      composite = CompositeStrategy([lppls_strategy, lead_lag_strategy], combiner)
    """

    def __init__(
        self,
        gate_index: int,
        gate_fn: Callable[[SignalResult], bool],
        main_index: int,
    ) -> None:
        """
        Parameters
        ----------
        gate_index : int
            results リスト内のゲート戦略のインデックス。
        gate_fn : Callable[[SignalResult], bool]
            True を返した場合に main 戦略を採用する。
        main_index : int
            results リスト内のメイン戦略のインデックス。
        """
        self._gate_idx = gate_index
        self._gate_fn = gate_fn
        self._main_idx = main_index

    def combine(
        self,
        results: list[SignalResult],
        context: StrategyContext,
    ) -> SignalResult:
        gate_result = results[self._gate_idx]
        if self._gate_fn(gate_result):
            return results[self._main_idx]
        # ゲートを通過しなかった場合は全アセットを NEUTRAL に
        main_result = results[self._main_idx]
        return SignalResult.neutral(
            strategy_type=StrategyType.COMPOSITE,
            reference_date=main_result.reference_date,
            asset_ids=[s.asset_id for s in main_result.signals],
        )


# ------------------------------------------------------------------
# CompositeStrategy
# ------------------------------------------------------------------


class CompositeStrategy:
    """複数の TradingStrategy を組み合わせる合成戦略。

    使用例 (LPPLS フィルター + LeadLag):
      composite = CompositeStrategy(
          strategies=[lppls_strategy, lead_lag_strategy],
          combiner=FilterCombiner(
              gate_index=0,
              gate_fn=lambda r: not r.has_signal,   # バブル未検知時のみ発動
              main_index=1,
          ),
      )
    """

    strategy_type = StrategyType.COMPOSITE

    def __init__(
        self,
        strategies: list[TradingStrategy],
        combiner: SignalCombiner,
    ) -> None:
        if len(strategies) < 2:
            raise ValueError("CompositeStrategy には 2 つ以上の戦略が必要です。")
        self._strategies = strategies
        self._combiner = combiner

    def validate(self, context: StrategyContext) -> None:
        """配下の全戦略の validate を呼ぶ。1 つでも失敗したら例外を伝播する。"""
        for strategy in self._strategies:
            strategy.validate(context)

    def compute(self, context: StrategyContext) -> SignalResult:
        """配下の全戦略を実行し、Combiner で合成して返す。"""
        results = [s.compute(context) for s in self._strategies]
        return self._combiner.combine(results, context)
