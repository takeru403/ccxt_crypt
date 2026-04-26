"""ポジション同期 UseCase。

取引所から保有ポジション一覧を取得し DB に UPSERT する（先物向け）。
"""

from decimal import Decimal

from src.domain.entity.trading import PositionEntity
from src.domain.ports.trading import AssetRepository, PositionRepository
from src.infra.crypt.ccxt_client import CcxtClient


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

        saved: list[PositionEntity] = []
        for pos in raw_positions:
            symbol: str = pos.get("symbol") or ""
            if not symbol:
                continue

            asset = await self._asset_repo.find_by_symbol(exchange_id, symbol)
            if asset is None:
                continue

            side = self._ccxt.parse_position_side(pos.get("side") or "")
            amount = Decimal(str(pos.get("contracts") or 0))
            entry_price_raw = pos.get("entryPrice")
            pnl_raw = pos.get("unrealizedPnl")
            avg_entry_price = Decimal(str(entry_price_raw)) if entry_price_raw else None
            unrealized_pnl = Decimal(str(pnl_raw)) if pnl_raw else None

            entity = await self._position_repo.upsert(
                account_id=account_id,
                asset_id=asset.id,
                side=side,
                amount=amount,
                avg_entry_price=avg_entry_price,
                unrealized_pnl=unrealized_pnl,
            )
            saved.append(entity)

        return saved
