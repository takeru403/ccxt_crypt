"""StrategyRegistry — 名前から TradingStrategy を取得するアプリケーション層レジストリ。

ドメイン層は戦略の実体を知らない。UseCase は本レジストリを通じて戦略を取得し、
StrategyContext を渡して compute() を呼ぶ。

新戦略の追加手順:
  1. src/domain/strategies/ に新クラスを実装
  2. 本ファイルの _build_default_registry() に登録するだけ

設計メモ:
  - StrategyRegistry は DI コンテナの役割も兼ねる（小規模なので DIFw は使わない）
  - 戦略インスタンスはシングルトン相当で生成・保持する（状態を持たないため安全）
  - 登録は文字列キー → TradingStrategy のマッピング
"""

from __future__ import annotations

from src.domain.ports.strategy import TradingStrategy
from src.domain.services.lead_lag import LeadLagService
from src.domain.services.lppls import LpplsService
from src.domain.strategies.composite import AverageScoreCombiner, CompositeStrategy, FilterCombiner
from src.domain.strategies.lead_lag import LeadLagStrategy
from src.domain.strategies.lppls import LpplsStrategy


class StrategyRegistry:
    """名前をキーに TradingStrategy を管理するレジストリ。

    使い方:
        registry = StrategyRegistry.build_default()
        strategy = registry.get("lead_lag")
        result = strategy.compute(context)
    """

    def __init__(self, strategies: dict[str, TradingStrategy]) -> None:
        self._strategies = strategies

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, name: str) -> TradingStrategy:
        """名前で戦略を取得する。未登録の場合は KeyError。"""
        if name not in self._strategies:
            registered = list(self._strategies.keys())
            raise KeyError(f"戦略 '{name}' は未登録です。登録済み: {registered}")
        return self._strategies[name]

    def register(self, name: str, strategy: TradingStrategy) -> None:
        """実行時に戦略を追加登録する。"""
        self._strategies[name] = strategy

    @property
    def names(self) -> list[str]:
        """登録済み戦略名の一覧を返す。"""
        return list(self._strategies.keys())

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def build_default(cls) -> StrategyRegistry:
        """デフォルト構成のレジストリを生成して返す。

        サービス依存はここで組み立てる（Poor Man's DI）。
        """
        lppls_svc = LpplsService()
        lead_lag_svc = LeadLagService()

        lppls = LpplsStrategy(service=lppls_svc)
        lead_lag = LeadLagStrategy(service=lead_lag_svc)

        # LPPLS をフィルターとして使う複合戦略
        # バブル未検知のときのみ LeadLag シグナルを採用する
        lppls_filtered_lead_lag = CompositeStrategy(
            strategies=[lppls, lead_lag],
            combiner=FilterCombiner(
                gate_index=0,
                gate_fn=lambda r: not r.has_signal,  # バブル未検知 = LPPLS がシグナルなし
                main_index=1,
            ),
        )

        # アンサンブル（平均スコア）
        ensemble = CompositeStrategy(
            strategies=[lppls, lead_lag],
            combiner=AverageScoreCombiner(long_threshold=0.1, short_threshold=-0.1),
        )

        strategies: dict[str, TradingStrategy] = {
            "lppls": lppls,
            "lead_lag": lead_lag,
            "lppls_filtered_lead_lag": lppls_filtered_lead_lag,
            "ensemble": ensemble,
        }
        return cls(strategies)
