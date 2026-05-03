"""バックテスト結果の可視化。

BacktestResult を受け取り matplotlib で4つのチャートを描画する。

描画するチャート:
  1. エクイティカーブ           - 資産推移
  2. ドローダウン               - ピーク比下落率
  3. トレード損益分布           - P&Lヒストグラム
  4. 勝ち負けトレード累積P&L   - 勝ち・負けのトレード損益の積み上げ

使い方:
    plotter = BacktestPlotter()
    plotter.plot(result)                        # 画面表示
    plotter.plot(result, save_path="out.png")   # ファイル保存
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

from src.domain.value_objects.backtest_result import BacktestResult


class BacktestPlotter:
    """BacktestResult を matplotlib チャートに変換するインフラサービス。"""

    def plot(
        self,
        result: BacktestResult,
        save_path: str | Path | None = None,
        show: bool = True,
    ) -> None:
        """4 パネルのバックテストレポートを描画する。

        Args:
            result:     RunBacktestUseCase が返す BacktestResult。
            save_path:  指定した場合は PNG/SVG として保存する。None なら保存しない。
            show:       True なら plt.show() を呼び出して画面表示する。
        """
        metrics = result.metrics
        fig = plt.figure(figsize=(14, 10))
        fig.suptitle(
            f"Backtest: {result.strategy_name} | {result.asset_id} | {result.timeframe}\n"
            f"{result.start.date()} → {result.end.date()}  "
            f"Return: {metrics.total_return_pct:+.2f}%  "
            f"Sharpe: {metrics.sharpe_ratio:.2f}  "
            f"MaxDD: {metrics.max_drawdown_pct:.2f}%  "
            f"Trades: {metrics.num_trades}  WinRate: {metrics.win_rate * 100:.1f}%",
            fontsize=11,
        )

        gs = fig.add_gridspec(3, 2, hspace=0.45, wspace=0.35)

        self._plot_equity(fig.add_subplot(gs[0, :]), result)
        self._plot_drawdown(fig.add_subplot(gs[1, :]), result)
        self._plot_pnl_hist(fig.add_subplot(gs[2, 0]), result)
        self._plot_cumulative_pnl(fig.add_subplot(gs[2, 1]), result)

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")

        if show:
            plt.show()
        else:
            plt.close(fig)

    # ------------------------------------------------------------------
    # 個別チャート
    # ------------------------------------------------------------------

    @staticmethod
    def _plot_equity(ax: plt.Axes, result: BacktestResult) -> None:
        """エクイティカーブ（資産推移）。"""
        equity = result.equity_curve
        if not equity:
            ax.set_title("Equity Curve (no data)")
            return

        xs = range(len(equity))
        ax.plot(xs, equity, color="#1f77b4", linewidth=1.5, label="Equity")
        ax.axhline(result.initial_capital, color="gray", linestyle="--", linewidth=0.8, label="Initial capital")

        # トレードのエントリー・エグジットをマーク
        for _trade in result.trades:
            # equity_curve のインデックスとトレード時刻の対応は step 単位のため近似表示
            ax.axvline(x=0, alpha=0)  # ダミー（後で refinement 可）

        ax.set_title("Equity Curve")
        ax.set_ylabel("Capital (JPY)")
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)

    @staticmethod
    def _plot_drawdown(ax: plt.Axes, result: BacktestResult) -> None:
        """ドローダウンチャート（ピーク比下落率）。"""
        equity = result.equity_curve
        if not equity:
            ax.set_title("Drawdown (no data)")
            return

        arr = np.array(equity, dtype=float)
        peak = np.maximum.accumulate(arr)
        drawdown = (arr - peak) / peak * 100.0  # 負の値

        xs = range(len(drawdown))
        ax.fill_between(xs, drawdown, 0, color="#d62728", alpha=0.4, label="Drawdown")
        ax.plot(xs, drawdown, color="#d62728", linewidth=0.8)
        ax.axhline(0, color="gray", linewidth=0.5)
        ax.set_title("Drawdown (%)")
        ax.set_ylabel("Drawdown (%)")
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:.1f}%"))
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)

    @staticmethod
    def _plot_pnl_hist(ax: plt.Axes, result: BacktestResult) -> None:
        """トレード損益率ヒストグラム。"""
        pnls = [t.pnl_pct * 100 for t in result.trades]
        if not pnls:
            ax.set_title("P&L Distribution (no trades)")
            return

        wins = [p for p in pnls if p >= 0]
        losses = [p for p in pnls if p < 0]

        bins = 20
        ax.hist(wins, bins=bins, color="#2ca02c", alpha=0.7, label=f"Win ({len(wins)})")
        ax.hist(losses, bins=bins, color="#d62728", alpha=0.7, label=f"Loss ({len(losses)})")
        ax.axvline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_title("Trade P&L Distribution")
        ax.set_xlabel("P&L (%)")
        ax.set_ylabel("Count")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)

    @staticmethod
    def _plot_cumulative_pnl(ax: plt.Axes, result: BacktestResult) -> None:
        """トレード累積損益（勝ち・負けを色分け）。"""
        trades = result.trades
        if not trades:
            ax.set_title("Cumulative P&L (no trades)")
            return

        cumulative = 0.0
        xs, ys, colors = [], [], []
        for i, trade in enumerate(trades):
            cumulative += trade.pnl_pct * 100
            xs.append(i + 1)
            ys.append(cumulative)
            colors.append("#2ca02c" if trade.pnl_pct >= 0 else "#d62728")

        ax.plot(xs, ys, color="#1f77b4", linewidth=1.2, label="Cumulative P&L")
        ax.scatter(xs, ys, c=colors, s=20, zorder=3)
        ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_title("Cumulative P&L (%)")
        ax.set_xlabel("Trade #")
        ax.set_ylabel("Cumulative P&L (%)")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
