"""残高同期 UseCase。

取引所から残高スナップショットを取得し DB に保存する。
"""

from decimal import Decimal

from src.domain.entity.trading import BalanceEntity
from src.domain.ports.trading import BalanceRepository
from src.domain.value_objects import Currency, Quantity
from src.domain.ports.trading.exchange_client import ExchangeClient


class SyncBalanceUseCase:
    """指定口座の残高を取引所から取得して DB に記録する。

    残高は上書き更新ではなくスナップショットとして追記するため、
    繰り返し呼び出すと時系列で残高変化を追跡できる。
    """

    def __init__(
        self,
        ccxt_client: ExchangeClient,
        balance_repo: BalanceRepository,
    ) -> None:
        self._ccxt = ccxt_client
        self._balance_repo = balance_repo

    async def run(self, account_id: int) -> list[BalanceEntity]:
        """残高を同期する。

        Args:
            account_id: DB 口座 ID。

        Returns:
            保存した BalanceEntity のリスト（残高 > 0 の通貨のみ）。
        """
        raw_balances = await self._ccxt.fetch_balance()

        saved: list[BalanceEntity] = []
        for currency_str, amounts in raw_balances.items():
            entity = await self._balance_repo.save(
                account_id=account_id,
                currency=Currency(value=currency_str),
                total=Quantity(value=Decimal(str(amounts["total"]))),
                free=Quantity(value=Decimal(str(amounts["free"]))),
                used=Quantity(value=Decimal(str(amounts["used"]))),
            )
            saved.append(entity)

        return saved
