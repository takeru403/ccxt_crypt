from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from src.domain.entity.trading import (
    AccountEntity,
    AssetEntity,
    BalanceEntity,
    ExchangeEntity,
    LpplsStateEntity,
    OHLCVEntity,
    OrderEntity,
    PositionEntity,
)
from src.domain.entity.trading.lead_lag_signal import LeadLagSignalEntity
from src.domain.entity.trading.sector_definition import SectorDefinitionEntity
from src.domain.enums.trading import (
    AccountType,
    AssetType,
    MarketType,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
)
from src.domain.value_objects import Currency, Fee, Pnl, Price, Quantity


class ExchangeRepository(Protocol):
    """取引所マスタの永続化を担う Port。"""

    async def get_or_create(
        self,
        name: str,
        market_type: MarketType,
        is_sandbox: bool,
    ) -> ExchangeEntity:
        """取引所マスタを取得または新規作成して返す。"""
        ...


class AccountRepository(Protocol):
    """口座の永続化・参照を担う Port。"""

    async def get_or_create(
        self,
        exchange_id: int,
        name: str,
        account_type: AccountType,
    ) -> AccountEntity:
        """口座を取得または新規作成して返す。"""
        ...

    async def find_by_id(self, account_id: int) -> AccountEntity | None:
        """IDで口座を取得する。存在しない場合は None を返す。"""
        ...

    async def find_by_exchange(self, exchange_id: int) -> list[AccountEntity]:
        """指定取引所に紐付く全口座を返す。"""
        ...


class AssetRepository(Protocol):
    """取引ペア（アセット）の永続化・参照を担う Port。"""

    async def get_or_create(
        self,
        exchange_id: int,
        symbol: str,
        asset_type: AssetType,
        base_asset: str | None = None,
        quote_asset: str | None = None,
        tick_size: Decimal | None = None,
        lot_size: Decimal | None = None,
    ) -> AssetEntity:
        """取引ペアを取得または新規作成して返す。"""
        ...

    async def find_by_symbol(
        self,
        exchange_id: int,
        symbol: str,
    ) -> AssetEntity | None:
        """シンボルで取引ペアを検索する。存在しない場合は None を返す。"""
        ...

    async def find_all_by_exchange(self, exchange_id: int) -> list[AssetEntity]:
        """指定取引所に紐付く全取引ペアを返す。"""
        ...


class OHLCVRepository(Protocol):
    """OHLCVローソク足の永続化・参照を担う Port。"""

    async def bulk_save(self, candles: list[OHLCVEntity]) -> None:
        """UPSERT でローソク足を一括保存する。

        同一 (asset_id, timeframe, ts) が既に存在する場合は上書きする。
        """
        ...

    async def find(
        self,
        asset_id: int,
        timeframe: str,
        since: datetime,
        until: datetime | None = None,
    ) -> list[OHLCVEntity]:
        """指定アセット・時間軸・期間のローソク足を ts 昇順で返す。"""
        ...

    async def find_latest_ts(
        self,
        asset_id: int,
        timeframe: str,
    ) -> datetime | None:
        """保存済みの最新ローソク足の ts を返す。差分取得の起点として使う。"""
        ...


class OrderRepository(Protocol):
    """注文の永続化・更新・参照を担う Port。"""

    async def create(
        self,
        account_id: int,
        asset_id: int,
        side: OrderSide,
        order_type: OrderType,
        amount: Decimal,
        price: Decimal | None = None,
        exchange_order_id: str | None = None,
        strategy_run_id: int | None = None,
    ) -> OrderEntity:
        """新規注文を DB に保存して OrderEntity を返す。"""
        ...

    async def update_status(
        self,
        exchange_order_id: str,
        status: OrderStatus,
        filled_amount: Quantity | None = None,
        avg_fill_price: Price | None = None,
        fee: Fee | None = None,
        fee_currency: Currency | None = None,
        closed_at: datetime | None = None,
    ) -> OrderEntity:
        """取引所からのコールバックを受けて注文状態を更新する。"""
        ...

    async def find_open(self, account_id: int) -> list[OrderEntity]:
        """指定口座の未約定注文を returned する。戦略停止時の一括キャンセルに使う。"""
        ...

    async def find_by_strategy_run(self, strategy_run_id: int) -> list[OrderEntity]:
        """指定戦略セッションに紐付く全注文を返す。"""
        ...


class BalanceRepository(Protocol):
    """残高スナップショットの永続化・参照を担う Port。"""

    async def save(
        self,
        account_id: int,
        currency: Currency,
        total: Quantity,
        free: Quantity,
        used: Quantity,
        recorded_at: datetime | None = None,
    ) -> BalanceEntity:
        """残高スナップショットを保存して BalanceEntity を返す。"""
        ...

    async def find_latest(self, account_id: int) -> list[BalanceEntity]:
        """通貨ごとの最新残高スナップショットを返す。"""
        ...


class PositionRepository(Protocol):
    """ポジションの UPSERT・参照を担う Port。"""

    async def upsert(
        self,
        account_id: int,
        asset_id: int,
        side: PositionSide,
        amount: Quantity,
        avg_entry_price: Price | None = None,
        unrealized_pnl: Pnl | None = None,
    ) -> PositionEntity:
        """ポジションを UPSERT する。(account_id, asset_id) がキー。"""
        ...

    async def find_by_account(self, account_id: int) -> list[PositionEntity]:
        """指定口座の全ポジションを返す。"""
        ...


class LpplsStateRepository(Protocol):
    """LPPLS フィッティング結果の永続化・参照を担う Port。"""

    async def save(self, state: LpplsStateEntity) -> LpplsStateEntity:
        """LPPLS 計算結果を保存して LpplsStateEntity を返す。

        state.id は DB 生成のため無視される（id=0 で渡すこと）。
        """
        ...

    async def find_latest(
        self,
        asset_id: int,
        timeframe: str,
        limit: int = 10,
    ) -> list[LpplsStateEntity]:
        """指定アセット・時間軸の最新 LPPLS 結果を computed_at 降順で返す。"""
        ...


class SectorRepository(Protocol):
    """セクター定義マスタの参照を担う Port。"""

    async def find_by_id(self, sector_id: int) -> SectorDefinitionEntity | None:
        """ID でセクター定義を取得する。存在しない場合は None を返す。"""
        ...


class LeadLagSignalRepository(Protocol):
    """リードラグシグナルの永続化・参照を担う Port。

    DB テーブル `lead_lag_signals` の実装は将来のマイグレーションで追加する。
    """

    async def bulk_save(self, signals: list[LeadLagSignalEntity]) -> list[LeadLagSignalEntity]:
        """1シグナル日分のセクターシグナル群を一括保存する。

        signals は同じ signal_date・strategy_run_id を持つことが多い。
        id は DB 生成のため無視される（id=0 で渡すこと）。
        """
        ...

    async def find_by_date(
        self,
        signal_date: date,
        strategy_run_id: int | None = None,
    ) -> list[LeadLagSignalEntity]:
        """指定シグナル日の全セクターシグナルを jp_asset_id 順で返す。

        strategy_run_id を指定すると特定の戦略セッションに絞り込む。
        """
        ...

    async def find_latest_date(
        self,
        strategy_run_id: int | None = None,
    ) -> date | None:
        """保存済みの最新シグナル日を返す。差分計算の起点として使う。"""
        ...
