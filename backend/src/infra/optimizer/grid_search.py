"""グリッドサーチによるパラメータ最適化。

param_grid に指定した全パラメータの組み合わせを網羅的に試す。
試行数 = 各パラメータのリスト長の積。

使い方:
    optimizer = GridSearchOptimizer(
        param_grid={
            "window_days": [100, 150, 200, 252],
            "short_threshold": [0.6, 0.7, 0.8],
        }
    )
    # → 4 × 3 = 12 通りを全試行
"""

from __future__ import annotations

from itertools import product


class GridSearchOptimizer:
    """全組み合わせを順番に試すグリッドサーチ。

    Optimizer Protocol を満たす。
    """

    def __init__(self, param_grid: dict[str, list]) -> None:
        """
        Args:
            param_grid: パラメータ名 → 試す値のリスト。
        """
        if not param_grid:
            raise ValueError("param_grid が空です。")

        keys = list(param_grid.keys())
        combos = list(product(*param_grid.values()))
        self._trials: list[dict] = [dict(zip(keys, combo, strict=False)) for combo in combos]
        self._idx: int = 0
        self._results: list[tuple[dict, float]] = []

    # ------------------------------------------------------------------

    def suggest(self) -> dict | None:
        if self._idx >= len(self._trials):
            return None
        params = self._trials[self._idx]
        self._idx += 1
        return params

    def report(self, params: dict, score: float) -> None:
        self._results.append((params, score))

    def best(self) -> tuple[dict, float] | None:
        if not self._results:
            return None
        return max(self._results, key=lambda x: x[1])

    # ------------------------------------------------------------------

    @property
    def total_trials(self) -> int:
        """総試行数。"""
        return len(self._trials)

    @property
    def completed_trials(self) -> int:
        """完了した試行数。"""
        return len(self._results)
