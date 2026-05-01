"""Optuna によるベイズ最適化。

optuna は optional 依存。インストールされていない場合は ImportError が発生する:
    uv add optuna

param_space の書式:
    {
        "window_days":      {"type": "int",         "low": 50,  "high": 300},
        "short_threshold":  {"type": "float",       "low": 0.5, "high": 0.9},
        "timeframe":        {"type": "categorical", "choices": ["1h", "4h", "1d"]},
    }

使い方:
    optimizer = OptunaOptimizer(
        param_space={
            "window_days":     {"type": "int",   "low": 50,  "high": 300},
            "short_threshold": {"type": "float", "low": 0.5, "high": 0.9},
        },
        n_trials=100,
    )
"""

from __future__ import annotations

from typing import Any


class OptunaOptimizer:
    """Optuna Study をラップしたベイズ最適化エンジン。

    Optimizer Protocol を満たす。
    suggest() と report() を交互に呼ぶことで、Optuna の TPE サンプラーが
    過去の試行から次の探索点を学習する。
    """

    def __init__(
        self,
        param_space: dict[str, dict[str, Any]],
        n_trials: int,
        direction: str = "maximize",
        study_name: str | None = None,
        seed: int | None = None,
    ) -> None:
        """
        Args:
            param_space:  パラメータ名 → {"type": ..., ...} の辞書。
            n_trials:     試行回数。
            direction:    "maximize" (スコア最大化) / "minimize"。
            study_name:   Optuna Study の名前（ログ用）。
            seed:         TPE サンプラーの乱数シード。
        """
        try:
            import optuna
        except ImportError as exc:
            raise ImportError(
                "OptunaOptimizer を使用するには optuna をインストールしてください: uv add optuna"
            ) from exc

        import optuna

        optuna.logging.set_verbosity(optuna.logging.WARNING)

        sampler = optuna.samplers.TPESampler(seed=seed)
        self._study = optuna.create_study(
            direction=direction,
            study_name=study_name or "optimize",
            sampler=sampler,
        )
        self._space = param_space
        self._n_trials = n_trials
        self._current_trial: Any = None  # optuna.Trial
        self._done: int = 0
        self._results: list[tuple[dict, float]] = []

    # ------------------------------------------------------------------

    def suggest(self) -> dict | None:
        if self._done >= self._n_trials:
            return None

        import optuna

        self._current_trial = self._study.ask()
        params: dict = {}

        for name, spec in self._space.items():
            ptype = spec["type"]
            if ptype == "int":
                params[name] = self._current_trial.suggest_int(name, spec["low"], spec["high"])
            elif ptype == "float":
                log = spec.get("log", False)
                params[name] = self._current_trial.suggest_float(name, spec["low"], spec["high"], log=log)
            elif ptype == "categorical":
                params[name] = self._current_trial.suggest_categorical(name, spec["choices"])
            else:
                raise ValueError(f"未対応の param type: {ptype!r}。'int' / 'float' / 'categorical' を使ってください。")

        return params

    def report(self, params: dict, score: float) -> None:
        if self._current_trial is None:
            raise RuntimeError("report() の前に suggest() を呼んでください。")
        self._study.tell(self._current_trial, score)
        self._results.append((params, score))
        self._done += 1
        self._current_trial = None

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

    @property
    def study(self) -> Any:
        """生の optuna.Study オブジェクト（可視化などに使う）。"""
        return self._study
