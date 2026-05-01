"""日米業種リードラグ戦略。

StrategyContext から米国・日本セクターの OHLCV とセクター情報を取り出し
LeadLagService でシグナルを計算して返す。

params キー:
  us_asset_ids  : list[int]  米国セクターのアセットID (S&P500 SPDR ETF 等)
  jp_asset_ids  : list[int]  日本セクターのアセットID (TOPIX-17 ETF 等)
  window_days   : int        ローリングウィンドウ長 L (デフォルト 60)
  n_factors     : int        使用する因子数 K (デフォルト 3)
  regularization: float      正則化強度 λ (デフォルト 0.9)
  quantile      : float      L/S の分位点 q (デフォルト 0.3)
"""

import numpy as np

from src.domain.enums.strategy import SignalDirection, StrategyType
from src.domain.exceptions import InsufficientOHLCVDataError, InvalidStrategyParameterError
from src.domain.services.lead_lag import LeadLagService
from src.domain.value_objects.lead_lag_config import LeadLagConfig
from src.domain.value_objects.signal_result import AssetSignal, SignalResult
from src.domain.value_objects.strategy_context import StrategyContext


class LeadLagStrategy:
    """部分空間正則化 PCA による日米業種リードラグ戦略。"""

    strategy_type = StrategyType.LEAD_LAG

    def __init__(self, service: LeadLagService) -> None:
        self._svc = service

    # ------------------------------------------------------------------

    def validate(self, context: StrategyContext) -> None:
        us_ids: list[int] = context.params.get("us_asset_ids", [])
        jp_ids: list[int] = context.params.get("jp_asset_ids", [])
        if not us_ids or not jp_ids:
            raise InvalidStrategyParameterError(
                "us_asset_ids/jp_asset_ids",
                "params に 'us_asset_ids' と 'jp_asset_ids' が必要です",
            )

        window: int = context.params.get("window_days", LeadLagConfig().window_days)
        for aid in us_ids + jp_ids:
            candles = context.ohlcv_by_asset.get(aid, [])
            # window + 1: ウィンドウ分の履歴 + 当日 1 本
            required = window + 1
            if len(candles) < required:
                raise InsufficientOHLCVDataError(
                    asset_id=aid,
                    required=required,
                    actual=len(candles),
                )

    def compute(self, context: StrategyContext) -> SignalResult:
        us_ids: list[int] = context.params["us_asset_ids"]
        jp_ids: list[int] = context.params["jp_asset_ids"]
        config = LeadLagConfig(
            window_days=context.params.get("window_days", 60),
            n_factors=context.params.get("n_factors", 3),
            regularization=context.params.get("regularization", 0.9),
            quantile=context.params.get("quantile", 0.3),
        )

        # ウィンドウ分の Close-to-Close リターンを構築
        us_returns, us_today = self._extract_returns(us_ids, config.window_days, context)
        jp_returns, _ = self._extract_returns(jp_ids, config.window_days, context)

        # セクターのシクリカル区分を取得
        us_cyclical = self._get_cyclical_labels(us_ids, context)
        jp_cyclical = self._get_cyclical_labels(jp_ids, context)

        result = self._svc.fit_and_signal(
            us_returns=us_returns,
            jp_returns=jp_returns,
            us_today=us_today,
            us_is_cyclical=us_cyclical,
            jp_is_cyclical=jp_cyclical,
            us_asset_ids=us_ids,
            jp_asset_ids=jp_ids,
            config=config,
        )

        # LeadLagResult → AssetSignal に変換
        max_abs = max(abs(s) for s in result.signal_scores) or 1.0
        signals: list[AssetSignal] = []
        for aid, score, weight in zip(result.jp_asset_ids, result.signal_scores, result.weights, strict=False):
            direction = self._to_direction(weight)
            confidence = abs(score) / max_abs  # スコアの相対的な強さを信頼度とする
            signals.append(
                AssetSignal(
                    asset_id=aid,
                    score=score,
                    direction=direction,
                    weight=weight,
                    confidence=float(min(max(confidence, 0.0), 1.0)),
                    raw={
                        "factor_scores": list(result.factor_scores),
                        "z_score": score,
                    },
                )
            )

        return SignalResult(
            strategy_type=self.strategy_type,
            reference_date=context.reference_date,
            signals=tuple(signals),
            metadata={
                "window_days": config.window_days,
                "n_factors": config.n_factors,
                "regularization": config.regularization,
                "quantile": config.quantile,
                "signal_dispersion": result.signal_dispersion,
            },
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _extract_returns(
        asset_ids: list[int],
        window: int,
        context: StrategyContext,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Close-to-Close リターン行列 (L, N) と当日リターンベクトル (N,) を返す。

        candles[-window-1:-1] がウィンドウ分の履歴、candles[-1] が当日。
        """
        columns = []
        today_row = []
        for aid in asset_ids:
            candles = context.ohlcv_by_asset[aid]
            closes = np.array([float(c.close.value) for c in candles])
            log_ret = np.diff(np.log(closes))  # len = len(closes) - 1
            window_ret = log_ret[-(window + 1) : -1]  # ウィンドウ内 (L 本)
            today_ret = float(log_ret[-1])  # 当日
            columns.append(window_ret)
            today_row.append(today_ret)
        return np.column_stack(columns), np.array(today_row)

    @staticmethod
    def _get_cyclical_labels(
        asset_ids: list[int],
        context: StrategyContext,
    ) -> list[bool | None]:
        """各アセットのシクリカル区分を取得する。セクター未設定の場合は None。"""
        labels: list[bool | None] = []
        for aid in asset_ids:
            asset = context.assets.get(aid)
            if asset is None or asset.sector_id is None:
                labels.append(None)
                continue
            sector = context.sectors.get(asset.sector_id)
            labels.append(sector.is_cyclical if sector else None)
        return labels

    @staticmethod
    def _to_direction(weight: float) -> SignalDirection:
        if weight > 0:
            return SignalDirection.LONG
        if weight < 0:
            return SignalDirection.SHORT
        return SignalDirection.NEUTRAL
