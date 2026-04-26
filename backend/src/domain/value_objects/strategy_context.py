from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from src.domain.entity.trading.asset import AssetEntity
from src.domain.entity.trading.ohlcv import OHLCVEntity
from src.domain.entity.trading.sector_definition import SectorDefinitionEntity


class StrategyContext(BaseModel):
    """すべての TradingStrategy に渡す共通入力コンテキスト。

    UseCase が DB からデータを取得して組み立て、strategy.validate() → strategy.compute() に渡す。

    各戦略が必要とするデータのみ使えばよく、不要なフィールドは空 dict / 空 list のままでよい。
    validate() でデータの存在チェックを行うため、compute() 内で KeyError が起きることはない。
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    reference_date: date = Field(
        description=(
            "シグナル生成の基準日。"
            "LPPLS では 'この日までのデータでフィット' を意味し、"
            "LeadLag では '米国当日クローズ後' に対応する。"
        )
    )
    ohlcv_by_asset: dict[int, list[OHLCVEntity]] = Field(
        default_factory=dict,
        description=(
            "asset_id → OHLCV リスト (ts 昇順)。UseCase が reference_date までの必要日数分を取得してセットする。"
        ),
    )
    assets: dict[int, AssetEntity] = Field(
        default_factory=dict,
        description="asset_id → AssetEntity。セクターIDや国コードの参照に使う。",
    )
    sectors: dict[int, SectorDefinitionEntity] = Field(
        default_factory=dict,
        description=(
            "sector_id → SectorDefinitionEntity。is_cyclical などのラベルを LeadLag の事前部分空間構築に使う。"
        ),
    )
    params: dict = Field(
        default_factory=dict,
        description=(
            "戦略固有のパラメータ。DB の strategies.params から渡す。"
            "例: {'asset_ids': [1,2], 'window_days': 252} など。"
        ),
    )
