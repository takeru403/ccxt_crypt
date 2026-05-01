"""ポジション同期 UseCase。

取引所から保有ポジション一覧を取得し DB に UPSERT する（先物向け）。
ccxt レスポンスのパースは ExchangePositionParser に委譲する。
"""

from decimal import Decimal

from src.domain.entity.trading import PositionEntity
from src.domain.ports.trading import AssetRepository, PositionRepository
from src.domain.value_objects import Pnl, Price, Quantity
from src.infra.crypt.ccxt_client import CcxtClient
from src.infra.crypt.exchange_position_parser import ExchangePositionParser


class SyncPositionsUseCase:
    """保有ポジションを取引所から取得して DB に反映する。

    (account_id, asset_id) をキーとして UPSERT するため、
    ポジションが解消されていても DB レコードは残る（amount=0 で更新）。
    """

    def __init__(
        self,
        ccxt_client: CcxtClient,
        position_repo: PositionRepository,
        asset_repo: AssetRepository,
    ) -> None:
        self._ccxt = ccxt_client
        self._position_repo = position_repo
        self._asset_repo = asset_repo

    async def run(self, account_id: int, exchange_id: int) -> list[PositionEntity]:
        """ポジションを同期する。

        Args:
            account_id: DB 口座 ID。
            exchange_id: DB 取引所 ID（アセット解決に使う）。

        Returns:
            UPSERT した PositionEntity のリスト。
        """
        raw_positions = await self._ccxt.fetch_positions()
        parsed_positions = ExchangePositionParser.parse_all(raw_positions)

        saved: list[PositionEntity] = []
        for pos in parsed_positions:
            asset = await self._asset_repo.find_by_symbol(exchange_id, pos.symbol)
            if asset is None:
                continue

            entity = await self._position_repo.upsert(
                account_id=account_id,
                asset_id=asset.id,
                side=pos.side,
                amount=Quantity(value=pos.amount),
                avg_entry_price=Price(value=pos.avg_entry_price) if pos.avg_entry_price is not None else None,
                unrealized_pnl=Pnl(value=pos.unrealized_pnl) if pos.unrealized_pnl is not None else None,
            )
            saved.append(entity)

        return saved
