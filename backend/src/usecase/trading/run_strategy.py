"""RunStrategyUseCase — 戦略の選択・実行・結果返却を担うアプリケーションサービス。

UseCase の責務:
  - StrategyRegistry から戦略を取得
  - リポジトリ・外部サービスからデータを集めて StrategyContext を構築
  - validate() → compute() の順で戦略を実行
  - SignalResult をそのまま返す（永続化は呼び出し元が判断）

副作用 (DB 読み込み) はここで行い、戦略本体は副作用なしの純粋計算に保つ。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.domain.ports.trading.repository import AssetRepository, OHLCVRepository, SectorRepository
from src.domain.value_objects.signal_result import SignalResult
from src.domain.value_objects.strategy_context import StrategyContext
from src.usecase.trading.strategy_registry import StrategyRegistry


@dataclass(frozen=True)
class RunStrategyInput:
    """RunStrategyUseCase への入力。"""

    strategy_name: str
    reference_date: date
    params: dict


class RunStrategyUseCase:
    """指定した戦略を実行して SignalResult を返すユースケース。

    使い方:
        use_case = RunStrategyUseCase(registry, ohlcv_repo, asset_repo)
        result = use_case.execute(RunStrategyInput(
            strategy_name="lead_lag",
            reference_date=date.today(),
            params={
                "us_asset_ids": [1, 2, 3],
                "jp_asset_ids": [10, 11, 12],
                "window_days": 60,
            },
        ))
    """

    def __init__(
        self,
        registry: StrategyRegistry,
        ohlcv_repo: OHLCVRepository,
        asset_repo: AssetRepository,
        sector_repo: SectorRepository | None = None,
    ) -> None:
        self._registry = registry
        self._ohlcv_repo = ohlcv_repo
        self._asset_repo = asset_repo
        self._sector_repo = sector_repo

    def execute(self, input: RunStrategyInput) -> SignalResult:
        strategy = self._registry.get(input.strategy_name)

        # 必要な asset_id を params から収集
        asset_ids: list[int] = self._collect_asset_ids(input.params)

        # OHLCV を一括取得 (window_days + 余裕分)
        window = input.params.get("window_days", 252)
        ohlcv_by_asset = {aid: self._ohlcv_repo.find_latest(aid, limit=window + 10) for aid in asset_ids}

        # アセット情報を取得
        assets = {
            aid: self._asset_repo.find_by_id(aid) for aid in asset_ids if self._asset_repo.find_by_id(aid) is not None
        }

        # セクター情報を取得（sector_repo が注入されている場合のみ）
        sector_ids = {a.sector_id for a in assets.values() if a.sector_id is not None}
        sectors = {}
        if sector_ids and self._sector_repo is not None:
            sectors = {sid: self._sector_repo.find_by_id(sid) for sid in sector_ids}

        context = StrategyContext(
            reference_date=input.reference_date,
            ohlcv_by_asset=ohlcv_by_asset,
            assets=assets,
            sectors=sectors,
            params=input.params,
        )

        strategy.validate(context)
        return strategy.compute(context)

    # ------------------------------------------------------------------

    @staticmethod
    def _collect_asset_ids(params: dict) -> list[int]:
        """params から全 asset_id を重複なく収集する。"""
        ids: set[int] = set()
        for key in ("asset_ids", "us_asset_ids", "jp_asset_ids"):
            ids.update(params.get(key, []))
        return sorted(ids)
