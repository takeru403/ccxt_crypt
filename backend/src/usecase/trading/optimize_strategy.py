"""戦略パラメータ最適化ユースケース。

Optimizer（グリッドサーチ / ランダムサーチ / Optuna など）を差し替えながら
バックテストを繰り返し、最良パラメータを探索する。

処理フロー:
  1. Optimizer.suggest() でパラメータを受け取る
  2. RunBacktestUseCase でバックテストを実行
  3. ObjectiveMetric に基づいてスコアを計算
  4. Optimizer.report() でスコアをフィードバック
  5. suggest() が None を返したら終了

使い方:
    # グリッドサーチ
    optimizer = GridSearchOptimizer(
        param_grid={"window_days": [100, 200, 252], "short_threshold": [0.6, 0.7, 0.8]},
    )
    uc = OptimizeStrategyUseCase(ohlcv_repo=repo, registry=StrategyRegistry.build_default())
    result = await uc.run(
        OptimizeInput(
            asset_id=1,
            strategy_name="lppls",
            timeframe="1d",
            start=datetime(2022, 1, 1, tzinfo=UTC),
            end=datetime(2023, 12, 31, tzinfo=UTC),
            window=252,
            metric=ObjectiveMetric.SHARPE,
        ),
        optimizer=optimizer,
    )
    print(result.best_params, result.best_score)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

from src.domain.ports.optimizer import ObjectiveMetric, Optimizer
from src.domain.ports.trading.repository import OHLCVRepository
from src.domain.value_objects.backtest_result import BacktestMetrics, BacktestResult
from src.usecase.trading.run_backtest import RunBacktestInput, RunBacktestUseCase
from src.usecase.trading.strategy_registry import StrategyRegistry

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# 入力 / 出力
# ------------------------------------------------------------------


@dataclass(frozen=True)
class OptimizeInput:
    """OptimizeStrategyUseCase への入力。"""

    asset_id: int
    strategy_name: str
    timeframe: str
    start: datetime
    end: datetime
    window: int = 252
    step: int = 1
    initial_capital: float = 10_000.0
    fee_rate: float = 0.001
    metric: ObjectiveMetric = ObjectiveMetric.SHARPE
    base_params: dict = field(default_factory=dict)   # 最適化しない固定パラメータ


@dataclass(frozen=True)
class TrialResult:
    """1 試行分の結果。"""

    trial_id: int
    params: dict
    score: float
    metrics: BacktestMetrics


@dataclass
class OptimizeResult:
    """OptimizeStrategyUseCase が返す最終結果。"""

    strategy_name: str
    asset_id: int
    metric: ObjectiveMetric
    best_params: dict
    best_score: float
    trials: list[TrialResult] = field(default_factory=list)

    @property
    def total_trials(self) -> int:
        return len(self.trials)


# ------------------------------------------------------------------
# ユースケース
# ------------------------------------------------------------------


class OptimizeStrategyUseCase:
    """任意の Optimizer を使って戦略パラメータを最適化する。"""

    def __init__(
        self,
        ohlcv_repo: OHLCVRepository,
        registry: StrategyRegistry,
    ) -> None:
        self._backtest_uc = RunBacktestUseCase(ohlcv_repo=ohlcv_repo, registry=registry)

    async def run(self, inp: OptimizeInput, optimizer: Optimizer) -> OptimizeResult:
        """最適化ループを実行して OptimizeResult を返す。"""
        trial_id = 0
        trials: list[TrialResult] = []

        while True:
            params = optimizer.suggest()
            if params is None:
                break

            trial_id += 1
            merged_params = {**inp.base_params, **params}

            # バックテスト実行
            bt_result = await self._run_backtest(inp, merged_params)
            score = _extract_score(bt_result, inp.metric)

            optimizer.report(params, score)

            trial = TrialResult(
                trial_id=trial_id,
                params=params,
                score=score,
                metrics=bt_result.metrics,
            )
            trials.append(trial)

            logger.info(
                "trial %d/%s  score=%.4f (%s)  params=%s",
                trial_id,
                getattr(optimizer, "total_trials", "?"),
                score,
                inp.metric.value,
                params,
            )

        best = optimizer.best()
        best_params, best_score = best if best else ({}, float("-inf"))

        return OptimizeResult(
            strategy_name=inp.strategy_name,
            asset_id=inp.asset_id,
            metric=inp.metric,
            best_params=best_params,
            best_score=best_score,
            trials=trials,
        )

    # ------------------------------------------------------------------

    async def _run_backtest(self, inp: OptimizeInput, params: dict) -> BacktestResult:
        return await self._backtest_uc.run(
            RunBacktestInput(
                asset_id=inp.asset_id,
                strategy_name=inp.strategy_name,
                timeframe=inp.timeframe,
                start=inp.start,
                end=inp.end,
                window=inp.window,
                step=inp.step,
                initial_capital=inp.initial_capital,
                fee_rate=inp.fee_rate,
                params=params,
            )
        )


# ------------------------------------------------------------------
# スコア抽出
# ------------------------------------------------------------------


def _extract_score(result: BacktestResult, metric: ObjectiveMetric) -> float:
    """BacktestResult から指定した評価指標のスコアを返す。"""
    m = result.metrics

    if metric == ObjectiveMetric.SHARPE:
        return m.sharpe_ratio

    if metric == ObjectiveMetric.TOTAL_RETURN:
        return m.total_return_pct

    if metric == ObjectiveMetric.CALMAR:
        # max_drawdown が 0 の場合（ドローダウンなし）はリターンをそのまま返す
        if m.max_drawdown_pct == 0:
            return m.total_return_pct
        return m.total_return_pct / m.max_drawdown_pct

    if metric == ObjectiveMetric.WIN_RATE:
        return m.win_rate

    return 0.0
