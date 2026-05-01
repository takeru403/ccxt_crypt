"""バックテスト結果を格納する値オブジェクト群。"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from src.domain.enums.strategy import SignalDirection


@dataclass(frozen=True)
class BacktestTrade:
    """1トレード分の記録。"""

    entry_ts: datetime
    exit_ts: datetime
    direction: SignalDirection
    entry_price: float
    exit_price: float
    pnl_pct: float  # フィー込み損益率 (例: 0.05 = +5%)

    @property
    def is_win(self) -> bool:
        return self.pnl_pct > 0


@dataclass(frozen=True)
class BacktestMetrics:
    """バックテスト全体の集計指標。"""

    total_return_pct: float      # 期間トータルリターン (%)
    num_trades: int
    win_rate: float              # 勝率 0〜1
    max_drawdown_pct: float      # 最大ドローダウン (%)
    sharpe_ratio: float          # 年率シャープレシオ (無リスクレート=0)
    avg_pnl_pct: float           # 平均損益率 (%)


@dataclass
class BacktestResult:
    """RunBacktestUseCase が返す最終結果。"""

    strategy_name: str
    asset_id: int
    timeframe: str
    start: datetime
    end: datetime
    initial_capital: float
    fee_rate: float

    trades: list[BacktestTrade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)  # 各ステップの資産額

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------

    @property
    def final_equity(self) -> float:
        return self.equity_curve[-1] if self.equity_curve else self.initial_capital

    @property
    def metrics(self) -> BacktestMetrics:
        total_return = (self.final_equity - self.initial_capital) / self.initial_capital * 100.0

        num = len(self.trades)
        win_rate = sum(1 for t in self.trades if t.is_win) / num if num else 0.0
        avg_pnl = sum(t.pnl_pct for t in self.trades) / num * 100.0 if num else 0.0

        max_dd = self._calc_max_drawdown()
        sharpe = self._calc_sharpe()

        return BacktestMetrics(
            total_return_pct=round(total_return, 4),
            num_trades=num,
            win_rate=round(win_rate, 4),
            max_drawdown_pct=round(max_dd, 4),
            sharpe_ratio=round(sharpe, 4),
            avg_pnl_pct=round(avg_pnl, 4),
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _calc_max_drawdown(self) -> float:
        """エクイティカーブからピーク対比最大ドローダウン (%) を計算する。"""
        if not self.equity_curve:
            return 0.0
        peak = self.equity_curve[0]
        max_dd = 0.0
        for eq in self.equity_curve:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100.0
            if dd > max_dd:
                max_dd = dd
        return max_dd

    def _calc_sharpe(self) -> float:
        """トレード損益率の列から年率シャープレシオを計算する。

        無リスクレート = 0 と仮定。年率換算は timeframe から推定。
        """
        returns = [t.pnl_pct for t in self.trades]
        if len(returns) < 2:
            return 0.0
        n = len(returns)
        mean = sum(returns) / n
        variance = sum((r - mean) ** 2 for r in returns) / (n - 1)
        std = math.sqrt(variance) if variance > 0 else 0.0
        if std == 0:
            return 0.0
        # 年率換算係数 (タイムフレームごとのトレード回数の平方根)
        annual_factor = math.sqrt(_annual_trades_estimate(self.timeframe, n, self.start, self.end))
        return (mean / std) * annual_factor


def _annual_trades_estimate(timeframe: str, num_trades: int, start: datetime, end: datetime) -> float:
    """期間・トレード数から年率換算係数を推定する。"""
    duration_days = max((end - start).days, 1)
    trades_per_day = num_trades / duration_days
    return trades_per_day * 365
