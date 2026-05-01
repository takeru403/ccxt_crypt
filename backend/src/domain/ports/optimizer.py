"""パラメータ最適化エンジンのポート定義。

UseCase はこの Protocol にのみ依存する。
infra 層の実装（GridSearch / RandomSearch / Optuna）は差し替え可能。

最適化のライフサイクル:
    while True:
        params = optimizer.suggest()    # 次のパラメータを要求
        if params is None:
            break                       # 終了条件を満たした
        score = backtest(params)
        optimizer.report(params, score) # 結果をフィードバック

    best_params, best_score = optimizer.best()
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol


class ObjectiveMetric(StrEnum):
    """最大化する評価指標。"""

    SHARPE = "sharpe"              # シャープレシオ
    TOTAL_RETURN = "total_return"  # トータルリターン (%)
    CALMAR = "calmar"              # トータルリターン ÷ 最大ドローダウン（下落リスク調整済み）
    WIN_RATE = "win_rate"          # 勝率


class Optimizer(Protocol):
    """パラメータ最適化エンジンのインターフェース。

    suggest → report のサイクルを繰り返す。
    suggest が None を返したら最適化終了。
    """

    def suggest(self) -> dict | None:
        """次に試すパラメータセットを返す。

        Returns:
            試すべきパラメータの辞書。
            全試行が完了した場合は None を返す。
        """
        ...

    def report(self, params: dict, score: float) -> None:
        """バックテスト結果をフィードバックする。

        Optuna などのベイズ最適化はここで次の提案を学習する。

        Args:
            params: suggest() が返したパラメータ。
            score:  評価スコア（高いほど良い）。
        """
        ...

    def best(self) -> tuple[dict, float] | None:
        """これまでの試行の中で最良のパラメータとスコアを返す。

        Returns:
            (best_params, best_score) のタプル。
            試行が 0 回の場合は None。
        """
        ...
