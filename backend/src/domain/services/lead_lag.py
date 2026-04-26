"""
日米業種リードラグ戦略のドメインサービス。

論文: 部分空間正則化付き主成分分析を用いた日米業種リードラグ投資戦略
      中川慧 et al., SIG-FIN-036-13

アルゴリズムの概要:
  1. 推定ウィンドウ内のリターンを標準化し相関行列 C_t を構築
  2. 事前部分空間 V_0 (グローバル / 国スプレッド / シクリカル-ディフェンシブ) を構築
  3. 事前行列 C_0 と C_t を λ で混合して正則化相関行列 C_t^reg を得る
  4. C_t^reg の上位 K 固有ベクトルを [V_{U,t}^K | V_{J,t}^K] に分割
  5. 米国当日リターン z_{U,t} を V_{U,t}^K に射影して因子スコア f_t を得る
  6. f_t を V_{J,t}^K で日本側に写像しシグナル z_{J,t+1} を得る
  7. 上位/下位 q 割をロング/ショートするポートフォリオウェイトを算出

I/O・副作用なし。LeadLagService は純粋計算のみを担う。
"""

import numpy as np

from src.domain.value_objects.lead_lag_config import LeadLagConfig
from src.domain.value_objects.lead_lag_result import LeadLagResult


class LeadLagService:
    """部分空間正則化 PCA を用いたリードラグシグナルを計算するドメインサービス。

    すべてのメソッドは副作用なし。UseCase がデータを渡して LeadLagResult を受け取る。
    """

    def fit_and_signal(
        self,
        us_returns: np.ndarray,
        jp_returns: np.ndarray,
        us_today: np.ndarray,
        us_is_cyclical: list[bool | None],
        jp_is_cyclical: list[bool | None],
        us_asset_ids: list[int],
        jp_asset_ids: list[int],
        config: LeadLagConfig,
        C_full: np.ndarray | None = None,
    ) -> LeadLagResult:
        """リードラグシグナルを計算してポートフォリオウェイトを返す。

        Parameters
        ----------
        us_returns : (L, N_US) ndarray
            推定ウィンドウ内の米国セクターの Close-to-Close リターン。
        jp_returns : (L, N_JP) ndarray
            推定ウィンドウ内の日本セクターの Close-to-Close リターン。
        us_today : (N_US,) ndarray
            当日（時点 t）の米国セクターの Close-to-Close リターン。
            このリターンから日本セクターの翌日（t+1）Open-to-Close を予測する。
        us_is_cyclical : list of bool | None, length N_US
            米国セクターのシクリカル区分 (True=シクリカル, False=ディフェンシブ, None=未分類)。
        jp_is_cyclical : list of bool | None, length N_JP
            日本セクターのシクリカル区分。
        us_asset_ids : list of int, length N_US
            米国セクターの DB アセットID。us_returns の列順と一致すること。
        jp_asset_ids : list of int, length N_JP
            日本セクターの DB アセットID。jp_returns の列順と一致すること。
        config : LeadLagConfig
            ハイパーパラメータ (L, K, λ, q)。
        C_full : (N_US+N_JP, N_US+N_JP) ndarray, optional
            事前部分空間の固有値推定に使う長期相関行列。
            None の場合はウィンドウ内の相関行列で代用する（精度が落ちる）。

        Returns
        -------
        LeadLagResult
            シグナルスコア・ポートフォリオウェイト・因子スコアを含む計算結果。
        """
        n_us = len(us_asset_ids)
        n_jp = len(jp_asset_ids)

        # --- Step 1: ウィンドウ内の標準化リターン行列 Z を構築 ---
        all_returns = np.concatenate([us_returns, jp_returns], axis=1)  # (L, N)
        mu = all_returns.mean(axis=0)  # (N,)
        sigma = all_returns.std(axis=0)  # (N,)
        sigma = np.where(sigma > 1e-10, sigma, 1e-10)
        Z = (all_returns - mu) / sigma  # (L, N)

        # --- Step 2: ウィンドウ内相関行列 C_t ---
        C_t = Z.T @ Z / len(Z)  # (N, N)

        # --- Step 3: 事前部分空間 V_0 を構築 ---
        V_0 = self._build_prior_subspace(n_us, n_jp, us_is_cyclical, jp_is_cyclical)

        # --- Step 4: 事前ターゲット行列 C_0 を算出 ---
        C_0 = self._compute_target_matrix(V_0, C_full if C_full is not None else C_t)

        # --- Step 5: 正則化相関行列 C_t^reg ---
        lam = config.regularization
        C_reg = lam * C_0 + (1.0 - lam) * C_t  # (N, N)

        # --- Step 6: 上位 K 固有ベクトルを米国・日本ブロックに分割 ---
        V_U_K, V_J_K = self._split_eigenvectors(C_reg, config.n_factors, n_us)

        # --- Step 7: 当日米国リターンを標準化して因子スコアを計算 ---
        mu_us = mu[:n_us]
        sigma_us = sigma[:n_us]
        z_U = (us_today - mu_us) / sigma_us  # (N_US,)
        f_t = V_U_K.T @ z_U  # (K,)

        # --- Step 8: 日本側シグナルスコアを算出 ---
        z_J = V_J_K @ f_t  # (N_JP,)

        # --- Step 9: ロング・ショートウェイト算出 ---
        weights, long_ids, short_ids = self._compute_weights(z_J, jp_asset_ids, config.quantile)

        return LeadLagResult(
            jp_asset_ids=tuple(jp_asset_ids),
            signal_scores=tuple(float(s) for s in z_J),
            weights=tuple(float(w) for w in weights),
            factor_scores=tuple(float(f) for f in f_t),
            long_asset_ids=long_ids,
            short_asset_ids=short_ids,
        )

    # ------------------------------------------------------------------
    # 事前部分空間
    # ------------------------------------------------------------------

    def _build_prior_subspace(
        self,
        n_us: int,
        n_jp: int,
        us_is_cyclical: list[bool | None],
        jp_is_cyclical: list[bool | None],
    ) -> np.ndarray:
        """論文 §3.1 の事前固有ベクトル V_0 ∈ R^{N×K_0} を構築する。

        3 つの直交ベクトルを Gram-Schmidt 法で構成する:
          v1 : グローバルファクター (全銘柄等ウェイト)
          v2 : 国スプレッドファクター (米国+, 日本-)
          v3 : シクリカル/ディフェンシブファクター

        Parameters
        ----------
        n_us, n_jp : int
            米国・日本のセクター数。
        us_is_cyclical, jp_is_cyclical : list of bool | None
            True=シクリカル, False=ディフェンシブ, None=未分類。

        Returns
        -------
        V_0 : (N, 3) ndarray
            列が互いに直交する事前固有ベクトル行列。
        """
        N = n_us + n_jp

        # v1: グローバルファクター
        v1 = np.ones(N) / np.sqrt(N)

        # v2: 国スプレッド (米国+, 日本-) → v1 に直交化
        raw_v2 = np.concatenate(
            [
                np.full(n_us, 1.0 / n_us),
                np.full(n_jp, -1.0 / n_jp),
            ]
        )
        raw_v2 -= (raw_v2 @ v1) * v1
        norm_v2 = np.linalg.norm(raw_v2)
        v2 = raw_v2 / norm_v2 if norm_v2 > 1e-10 else np.zeros(N)

        # v3: シクリカル(+1) / ディフェンシブ(-1) / 未分類(0) → v1, v2 に直交化
        cycl_sign = np.array(
            [1.0 if c is True else (-1.0 if c is False else 0.0) for c in list(us_is_cyclical) + list(jp_is_cyclical)]
        )
        cycl_sign -= (cycl_sign @ v1) * v1
        cycl_sign -= (cycl_sign @ v2) * v2
        norm_v3 = np.linalg.norm(cycl_sign)
        v3 = cycl_sign / norm_v3 if norm_v3 > 1e-10 else np.zeros(N)

        return np.column_stack([v1, v2, v3])  # (N, 3)

    # ------------------------------------------------------------------
    # 事前ターゲット行列
    # ------------------------------------------------------------------

    def _compute_target_matrix(
        self,
        V_0: np.ndarray,
        C_full: np.ndarray,
    ) -> np.ndarray:
        """論文 §3.1 の事前エクスポージャー C_0 を算出する。

        事前固有値 λ_k^prior = v_k^T C_full v_k を用いて
          C_0^raw = V_0 diag(λ^prior) V_0^T
        を構成し、対角要素を 1 に正規化して相関行列に変換する。

        Parameters
        ----------
        V_0 : (N, K_0) ndarray
            事前固有ベクトル行列。
        C_full : (N, N) ndarray
            長期相関行列（事前方向の固有値推定に使用）。

        Returns
        -------
        C_0 : (N, N) ndarray
            正規化済み事前ターゲット行列。
        """
        lambda_prior = np.diag(V_0.T @ C_full @ V_0)  # (K_0,)
        C_0_raw = V_0 @ np.diag(lambda_prior) @ V_0.T  # (N, N)

        # 対角要素で正規化して相関行列に変換
        diag_vals = np.diag(C_0_raw)
        diag_vals = np.where(diag_vals > 1e-10, diag_vals, 1e-10)
        D_inv_sqrt = np.diag(1.0 / np.sqrt(diag_vals))
        C_0 = D_inv_sqrt @ C_0_raw @ D_inv_sqrt
        np.fill_diagonal(C_0, 1.0)
        return C_0

    # ------------------------------------------------------------------
    # 固有分解・ブロック分割
    # ------------------------------------------------------------------

    def _split_eigenvectors(
        self,
        C_reg: np.ndarray,
        K: int,
        n_us: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        """正則化相関行列を固有分解し上位 K 固有ベクトルを米国・日本ブロックに分割する。

        np.linalg.eigh は固有値を昇順で返すため、末尾 K 列が上位固有ベクトル。

        Parameters
        ----------
        C_reg : (N, N) ndarray
            正則化済み相関行列。
        K : int
            使用する因子数。
        n_us : int
            米国セクター数 (先頭 n_us 行が米国ブロック)。

        Returns
        -------
        V_U_K : (N_US, K) ndarray
        V_J_K : (N_JP, K) ndarray
        """
        _, eigenvectors = np.linalg.eigh(C_reg)  # 固有値昇順
        V_K = eigenvectors[:, -K:]  # (N, K)
        V_U_K = V_K[:n_us, :]  # (N_US, K)
        V_J_K = V_K[n_us:, :]  # (N_JP, K)
        return V_U_K, V_J_K

    # ------------------------------------------------------------------
    # ポートフォリオウェイト
    # ------------------------------------------------------------------

    def _compute_weights(
        self,
        signal_scores: np.ndarray,
        asset_ids: list[int],
        quantile: float,
    ) -> tuple[np.ndarray, tuple[int, ...], tuple[int, ...]]:
        """シグナルスコアの上位/下位 q 割に等ウェイトを割り当てる。

        Parameters
        ----------
        signal_scores : (N_JP,) ndarray
            日本セクターのシグナルスコア z_{J,t+1}。
        asset_ids : list of int
            signal_scores と同順のアセットID。
        quantile : float
            ロング・ショートの分位点 q。

        Returns
        -------
        weights : (N_JP,) ndarray
        long_asset_ids : tuple of int
        short_asset_ids : tuple of int
        """
        n_jp = len(signal_scores)
        n_q = max(1, int(n_jp * quantile))
        sorted_idx = np.argsort(signal_scores)

        long_idx = sorted_idx[-n_q:]  # スコア上位
        short_idx = sorted_idx[:n_q]  # スコア下位

        weights = np.zeros(n_jp)
        weights[long_idx] = 1.0 / n_q
        weights[short_idx] = -1.0 / n_q

        long_ids = tuple(asset_ids[i] for i in long_idx)
        short_ids = tuple(asset_ids[i] for i in short_idx)

        return weights, long_ids, short_ids
