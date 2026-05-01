"""ランダムサーチによるパラメータ最適化。

param_space の各パラメータからランダムにサンプリングして n_trials 回試す。
グリッドサーチより探索空間が大きい場合に有効。

使い方:
    optimizer = RandomSearchOptimizer(
        param_space={
            "window_days": [50, 75, 100, 150, 200, 252, 300],
            "short_threshold": [0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8],
        },
        n_trials=30,
        seed=42,
    )
"""

from __future__ import annotations

import random


class RandomSearchOptimizer:
    """指定空間からランダムサンプリングして n_trials 回試す。

    Optimizer Protocol を満たす。
    """

    def __init__(
        self,
        param_space: dict[str, list],
        n_trials: int,
        seed: int | None = None,
    ) -> None:
        """
        Args:
            param_space: パラメータ名 → 選択肢リスト。
            n_trials:    試行回数。
            seed:        再現性のための乱数シード。
        """
        if not param_space:
            raise ValueError("param_space が空です。")
        if n_trials <= 0:
            raise ValueError(f"n_trials は 1 以上で指定してください: {n_trials}")

        self._space = param_space
        self._n_trials = n_trials
        self._rng = random.Random(seed)
        self._done: int = 0
        self._results: list[tuple[dict, float]] = []

    # ------------------------------------------------------------------

    def suggest(self) -> dict | None:
        if self._done >= self._n_trials:
            return None
        self._done += 1
        return {name: self._rng.choice(choices) for name, choices in self._space.items()}

    def report(self, params: dict, score: float) -> None:
        self._results.append((params, score))

    def best(self) -> tuple[dict, float] | None:
        if not self._results:
            return None
        return max(self._results, key=lambda x: x[1])

    # ------------------------------------------------------------------

    @property
    def total_trials(self) -> int:
        return self._n_trials

    @property
    def completed_trials(self) -> int:
        return len(self._results)
