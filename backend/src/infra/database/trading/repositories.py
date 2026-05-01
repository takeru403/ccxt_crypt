from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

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

from .account import Account
from .asset import Asset
from .balance import Balance
from .exchange import Exchange
from .lppls_state import LpplsState
from .ohlcv import OHLCV
from .order import Order
from .position import Position
from .sector_definition import SectorDefinition


class ExchangeRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self,
        name: str,
        market_type: MarketType,
        is_sandbox: bool,
    ) -> ExchangeEntity:
        stmt = select(Exchange).where(Exchange.name == name)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            obj = Exchange(name=name, market_type=market_type, is_sandbox=is_sandbox)
            self._session.add(obj)
            await self._session.flush()
        return ExchangeEntity.from_orm(obj)


class AccountRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self,
        exchange_id: int,
        name: str,
        account_type: AccountType,
    ) -> AccountEntity:
        stmt = select(Account).where(
            Account.exchange_id == exchange_id,
            Account.name == name,
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            obj = Account(
                exchange_id=exchange_id,
                name=name,
                account_type=account_type,
            )
            self._session.add(obj)
            await self._session.flush()
        return AccountEntity.from_orm(obj)

    async def find_by_id(self, account_id: int) -> AccountEntity | None:
        stmt = select(Account).where(Account.id == account_id)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return AccountEntity.from_orm(obj) if obj else None

    async def find_by_exchange(self, exchange_id: int) -> list[AccountEntity]:
        stmt = select(Account).where(Account.exchange_id == exchange_id)
        result = await self._session.execute(stmt)
        return [AccountEntity.from_orm(row) for row in result.scalars().all()]


class AssetRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
        stmt = select(Asset).where(
            Asset.exchange_id == exchange_id,
            Asset.symbol == symbol,
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            obj = Asset(
                exchange_id=exchange_id,
                symbol=symbol,
                asset_type=asset_type,
                base_asset=base_asset,
                quote_asset=quote_asset,
                tick_size=float(tick_size) if tick_size is not None else None,
                lot_size=float(lot_size) if lot_size is not None else None,
            )
            self._session.add(obj)
            await self._session.flush()
        return AssetEntity.from_orm(obj)

    async def find_by_symbol(
        self,
        exchange_id: int,
        symbol: str,
    ) -> AssetEntity | None:
        stmt = select(Asset).where(
            Asset.exchange_id == exchange_id,
            Asset.symbol == symbol,
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return AssetEntity.from_orm(obj) if obj else None

    async def find_all_by_exchange(self, exchange_id: int) -> list[AssetEntity]:
        stmt = select(Asset).where(Asset.exchange_id == exchange_id)
        result = await self._session.execute(stmt)
        return [AssetEntity.from_orm(row) for row in result.scalars().all()]


class OHLCVRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def bulk_save(self, candles: list[OHLCVEntity]) -> None:
        if not candles:
            return
        rows = [
            {
                "asset_id": c.asset_id,
                "timeframe": c.timeframe.value,
                "ts": c.ts,
                "open": float(c.open.value),
                "high": float(c.high.value),
                "low": float(c.low.value),
                "close": float(c.close.value),
                "volume": float(c.volume.value),
            }
            for c in candles
        ]
        stmt = pg_insert(OHLCV).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["asset_id", "timeframe", "ts"],
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "volume": stmt.excluded.volume,
            },
        )
        await self._session.execute(stmt)

    async def find(
        self,
        asset_id: int,
        timeframe: str,
        since: datetime,
        until: datetime | None = None,
    ) -> list[OHLCVEntity]:
        stmt = (
            select(OHLCV)
            .where(
                OHLCV.asset_id == asset_id,
                OHLCV.timeframe == timeframe,
                OHLCV.ts >= since,
            )
            .order_by(OHLCV.ts.asc())
        )
        if until is not None:
            stmt = stmt.where(OHLCV.ts <= until)
        result = await self._session.execute(stmt)
        return [OHLCVEntity.from_orm(row) for row in result.scalars().all()]

    async def find_latest_ts(
        self,
        asset_id: int,
        timeframe: str,
    ) -> datetime | None:
        stmt = select(func.max(OHLCV.ts)).where(
            OHLCV.asset_id == asset_id,
            OHLCV.timeframe == timeframe,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()


class OrderRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
        obj = Order(
            account_id=account_id,
            asset_id=asset_id,
            side=side,
            order_type=order_type,
            status=OrderStatus.OPEN,
            amount=float(amount),
            price=float(price) if price is not None else None,
            filled_amount=0.0,
            exchange_order_id=exchange_order_id,
            strategy_run_id=strategy_run_id,
        )
        self._session.add(obj)
        await self._session.flush()
        return OrderEntity.from_orm(obj)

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
        stmt = select(Order).where(Order.exchange_order_id == exchange_order_id)
        result = await self._session.execute(stmt)
        obj = result.scalar_one()

        obj.status = status
        if filled_amount is not None:
            obj.filled_amount = float(filled_amount.value)
        if avg_fill_price is not None:
            obj.avg_fill_price = float(avg_fill_price.value)
        if fee is not None:
            obj.fee = float(fee.value)
        if fee_currency is not None:
            obj.fee_currency = fee_currency.value
        if closed_at is not None:
            obj.closed_at = closed_at

        await self._session.flush()
        return OrderEntity.from_orm(obj)

    async def find_open(self, account_id: int) -> list[OrderEntity]:
        stmt = select(Order).where(
            Order.account_id == account_id,
            Order.status == OrderStatus.OPEN,
        )
        result = await self._session.execute(stmt)
        return [OrderEntity.from_orm(row) for row in result.scalars().all()]

    async def find_by_strategy_run(self, strategy_run_id: int) -> list[OrderEntity]:
        stmt = select(Order).where(Order.strategy_run_id == strategy_run_id)
        result = await self._session.execute(stmt)
        return [OrderEntity.from_orm(row) for row in result.scalars().all()]


class BalanceRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self,
        account_id: int,
        currency: Currency,
        total: Quantity,
        free: Quantity,
        used: Quantity,
        recorded_at: datetime | None = None,
    ) -> BalanceEntity:
        obj = Balance(
            account_id=account_id,
            currency=currency.value,
            total=float(total.value),
            free=float(free.value),
            used=float(used.value),
            recorded_at=recorded_at or datetime.now(tz=UTC),
        )
        self._session.add(obj)
        await self._session.flush()
        return BalanceEntity.from_orm(obj)

    async def find_latest(self, account_id: int) -> list[BalanceEntity]:
        # 通貨ごとの最新スナップショットを取得する
        subq = (
            select(
                Balance.currency,
                func.max(Balance.recorded_at).label("max_ts"),
            )
            .where(Balance.account_id == account_id)
            .group_by(Balance.currency)
            .subquery()
        )
        stmt = (
            select(Balance)
            .join(
                subq,
                (Balance.currency == subq.c.currency) & (Balance.recorded_at == subq.c.max_ts),
            )
            .where(Balance.account_id == account_id)
        )
        result = await self._session.execute(stmt)
        return [BalanceEntity.from_orm(row) for row in result.scalars().all()]


class PositionRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(
        self,
        account_id: int,
        asset_id: int,
        side: PositionSide,
        amount: Quantity,
        avg_entry_price: Price | None = None,
        unrealized_pnl: Pnl | None = None,
    ) -> PositionEntity:
        stmt = select(Position).where(
            Position.account_id == account_id,
            Position.asset_id == asset_id,
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()

        amt = float(amount.value)
        entry_price = float(avg_entry_price.value) if avg_entry_price is not None else None
        pnl = float(unrealized_pnl.value) if unrealized_pnl is not None else None

        if obj is None:
            obj = Position(
                account_id=account_id,
                asset_id=asset_id,
                side=side,
                amount=amt,
                avg_entry_price=entry_price,
                unrealized_pnl=pnl,
            )
            self._session.add(obj)
        else:
            obj.side = side
            obj.amount = amt
            obj.avg_entry_price = entry_price
            obj.unrealized_pnl = pnl

        await self._session.flush()
        return PositionEntity.from_orm(obj)

    async def find_by_account(self, account_id: int) -> list[PositionEntity]:
        stmt = select(Position).where(Position.account_id == account_id)
        result = await self._session.execute(stmt)
        return [PositionEntity.from_orm(row) for row in result.scalars().all()]


class LpplsStateRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, state: LpplsStateEntity) -> LpplsStateEntity:
        obj = LpplsState(
            asset_id=state.asset_id,
            timeframe=state.timeframe.value,
            computed_at=state.computed_at,
            window_start=state.window_start,
            window_end=state.window_end,
            bubble_confidence=state.bubble_confidence,
            tc_estimate=state.tc_estimate,
            oscillation_phase=state.oscillation_phase,
            fit_residual=state.fit_residual,
            params=state.params,
            is_valid=state.is_valid,
        )
        self._session.add(obj)
        await self._session.flush()
        return LpplsStateEntity.from_orm(obj)

    async def find_latest(
        self,
        asset_id: int,
        timeframe: str,
        limit: int = 10,
    ) -> list[LpplsStateEntity]:
        stmt = (
            select(LpplsState)
            .where(
                LpplsState.asset_id == asset_id,
                LpplsState.timeframe == timeframe,
            )
            .order_by(LpplsState.computed_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [LpplsStateEntity.from_orm(row) for row in result.scalars().all()]


class SectorRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_by_id(self, sector_id: int) -> SectorDefinitionEntity | None:
        stmt = select(SectorDefinition).where(SectorDefinition.id == sector_id)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        if obj is None:
            return None
        return SectorDefinitionEntity(
            id=obj.id,
            classification=obj.classification,
            sector_code=obj.sector_code,
            sector_name_ja=obj.sector_name_ja,
            sector_name_en=obj.sector_name_en,
            is_cyclical=obj.is_cyclical,
        )
