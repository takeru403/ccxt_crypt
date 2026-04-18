"""
LPPLS (Log-Periodic Power Law Singularity) model for bubble/crash detection.

Model: ln(p(t)) = A + B*(tc - t)^m + C*(tc - t)^m * cos(ω*ln(tc - t) - φ)

Parameters
----------
tc    : critical time (predicted crash/peak time)
m     : power-law exponent, typically 0.1 < m < 0.9
omega : log-periodic angular frequency, typically 6 < ω < 13
phi   : phase offset
A     : log-price at tc
B     : amplitude of power-law growth (B < 0 for bubble)
C     : amplitude of log-periodic oscillation
"""

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, computed_field
from scipy.optimize import differential_evolution, minimize


class LPPLSResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    tc: float = Field(description="臨界時刻。バブル崩壊またはピークが予測される時刻（入力の times と同じ単位）")
    m: float = Field(description="べき乗則指数。0.1〜0.9 が妥当な範囲で、値が小さいほど崩壊直前の加速が急峻")
    omega: float = Field(description="対数周期角周波数。通常 6〜13 の範囲で、価格の振動サイクルの速さを表す")
    phi: float = Field(description="位相オフセット。対数周期振動の初期位相（ラジアン）")
    A: float = Field(description="tc 時点での対数価格の基準レベル")
    B: float = Field(description="べき乗則成長の振幅。負の値はバブル的な超加速成長を示す")
    C: float = Field(description="対数周期振動の振幅。絶対値が大きいほど振動が顕著")
    residual: float = Field(description="残差平方和。値が小さいほどモデルのフィット精度が高い")

    @computed_field
    @property
    def is_bubble(self) -> bool:
        """B < 0 かつ m が妥当な範囲であればバブル状態と判定"""
        return self.B < 0 and 0.1 < self.m < 0.9


def _lppls(t: np.ndarray, tc: float, m: float, omega: float, phi: float,
           A: float, B: float, C: float) -> np.ndarray:
    dt = tc - t
    dt = np.where(dt > 0, dt, 1e-10)  # tc より前のデータのみ有効
    return A + (dt ** m) * (B + C * np.cos(omega * np.log(dt) - phi))


def _linear_params(t: np.ndarray, log_price: np.ndarray,
                   tc: float, m: float, omega: float, phi: float
                   ) -> tuple[float, float, float, float]:
    """tc, m, omega, phi を固定したとき A, B, C を最小二乗で解く（線形部分）"""
    dt = tc - t
    dt = np.where(dt > 0, dt, 1e-10)
    f = dt ** m
    g = f * np.cos(omega * np.log(dt) - phi)

    # 設計行列 [1, f, g] で線形回帰
    X = np.column_stack([np.ones(len(t)), f, g])
    result, _, _, _ = np.linalg.lstsq(X, log_price, rcond=None)
    A, B, C = result
    residual = float(np.sum((log_price - X @ result) ** 2))
    return A, B, C, residual


def _objective(params: np.ndarray, t: np.ndarray, log_price: np.ndarray) -> float:
    tc, m, omega, phi = params
    if tc <= t[-1]:  # tc は観測期間より後でなければならない
        return 1e10
    _, _, _, residual = _linear_params(t, log_price, tc, m, omega, phi)
    return residual


def fit_lppls(
    times: list[float] | np.ndarray,
    prices: list[float] | np.ndarray,
    tc_range: tuple[float, float] | None = None,
) -> LPPLSResult:
    """
    時系列価格データに LPPLS モデルをフィットする。

    Parameters
    ----------
    times  : 時刻列（Unix timestamp 秒 または 連番インデックスなど）
    prices : 対応する価格列（正の実数）
    tc_range : tc の探索範囲 (lower, upper)。
               None の場合はデータ末尾から +5% ~ +50% の範囲を使用。

    Returns
    -------
    LPPLSResult
    """
    t = np.asarray(times, dtype=float)
    p = np.asarray(prices, dtype=float)
    log_price = np.log(p)

    t_end = t[-1]
    t_span = t_end - t[0]

    if tc_range is None:
        tc_low = t_end + t_span * 0.05
        tc_high = t_end + t_span * 0.50
    else:
        tc_low, tc_high = tc_range

    bounds = [
        (tc_low, tc_high),   # tc
        (0.1, 0.9),          # m
        (2.0, 25.0),         # omega
        (0.0, 2 * np.pi),    # phi
    ]

    # 大域最適化（差分進化）で粗い解を求める
    de_result = differential_evolution(
        _objective,
        bounds,
        args=(t, log_price),
        seed=42,
        maxiter=300,
        tol=1e-6,
        workers=1,
    )

    # 局所最適化で精緻化
    local_result = minimize(
        _objective,
        de_result.x,
        args=(t, log_price),
        method="L-BFGS-B",
        bounds=bounds,
    )

    best = local_result.x if local_result.fun < de_result.fun else de_result.x
    tc, m, omega, phi = best
    A, B, C, residual = _linear_params(t, log_price, tc, m, omega, phi)

    return LPPLSResult(tc=tc, m=m, omega=omega, phi=phi, A=A, B=B, C=C, residual=residual)


def predict_price(result: LPPLSResult, times: list[float] | np.ndarray) -> np.ndarray:
    """フィット済み LPPLS パラメータから価格の予測値を返す（指数スケール）"""
    t = np.asarray(times, dtype=float)
    log_pred = _lppls(t, result.tc, result.m, result.omega, result.phi,
                      result.A, result.B, result.C)
    return np.exp(log_pred)
