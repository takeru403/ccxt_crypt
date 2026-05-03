"""注文執行ユースケース群。

PlaceOrderUseCase  : 取引所へ注文を発行し DB に記録する。
PollOrderUseCase   : 取引所の最新状態を取得して DB を更新する。
CancelOrderUseCase : 未約定注文をキャンセルして DB を更新する。

処理フロー (PlaceOrder):
  1. CcxtClient.place_order() で取引所へ注文発行
  2. 取引所レスポンスをパースして exchange_order_id・ステータスを取得
  3. OrderRepository.create() で DB に注文を記録
  4. 成行注文など即時約定の場合は update_status() で状態を同期
  5. OrderEntity を返す
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from src.domain.entity.trading.order import OrderEntity
from src.domain.enums.trading import OrderSide, OrderStatus, OrderType
from src.domain.ports.notification.client import NotificationClient, NotificationLevel
from src.domain.ports.trading.exchange_client import ExchangeClient
from src.domain.ports.trading.repository import OrderRepository
from src.domain.value_objects import Currency, Fee, Price, Quantity
from src.infra.crypt.exchange_order_parser import ExchangeOrderParser, ParsedOrderResponse

# ------------------------------------------------------------------
# PlaceOrderUseCase
# ------------------------------------------------------------------


@dataclass(frozen=True)
class PlaceOrderInput:
    """PlaceOrderUseCase への入力。"""

    account_id: int
    asset_id: int
    symbol: str  # 例: "BTC/USDT"
    side: OrderSide
    order_type: OrderType
    amount: Decimal  # 発注数量
    price: Decimal | None = None  # 指値価格。成行は None
    strategy_run_id: int | None = None
    params: dict = field(default_factory=dict)  # 取引所固有パラメータ (例: reduceOnly)


class PlaceOrderUseCase:
    """取引所へ注文を発行し、結果を DB に記録して OrderEntity を返す。

    使い方:
        uc = PlaceOrderUseCase(ccxt_client=client, order_repo=repo, notifier=notifier)
        order = await uc.run(PlaceOrderInput(
            account_id=1,
            asset_id=1,
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            amount=Decimal("0.001"),
        ))
    """

    def __init__(
        self,
        ccxt_client: ExchangeClient,
        order_repo: OrderRepository,
        notifier: NotificationClient | None = None,
    ) -> None:
        self._client = ccxt_client
        self._repo = order_repo
        self._notifier = notifier

    async def run(self, inp: PlaceOrderInput) -> OrderEntity:
        # 1. 取引所へ注文発行
        raw = await self._client.place_order(
            symbol=inp.symbol,
            side=inp.side,
            order_type=inp.order_type,
            amount=inp.amount,
            price=inp.price,
            params=inp.params or None,
        )

        parsed = ExchangeOrderParser.parse(raw)

        # 2. DB に注文を記録（exchange_order_id 付きで即時保存）
        order = await self._repo.create(
            account_id=inp.account_id,
            asset_id=inp.asset_id,
            side=inp.side,
            order_type=inp.order_type,
            amount=inp.amount,
            price=inp.price,
            exchange_order_id=parsed.exchange_order_id,
            strategy_run_id=inp.strategy_run_id,
        )

        # 3. 即時約定（成行など）の場合は状態を同期
        if parsed.status != OrderStatus.OPEN:
            order = await self._repo.update_status(
                exchange_order_id=parsed.exchange_order_id,
                status=parsed.status,
                **_to_update_kwargs(parsed),
            )

        # 4. Slack 通知
        if self._notifier:
            price_str = (
                f"@ {parsed.avg_fill_price}" if parsed.avg_fill_price else f"指値 {inp.price}" if inp.price else "成行"
            )
            body = (
                f"シンボル: {inp.symbol}\n"
                f"方向: {inp.side.value}  種別: {inp.order_type.value}\n"
                f"数量: {inp.amount}  {price_str}\n"
                f"ステータス: {parsed.status.value}  ID: {parsed.exchange_order_id}"
            )
            await self._notifier.send(
                title=f"注文{'約定' if parsed.status == OrderStatus.CLOSED else '発行'}: {inp.symbol}",
                body=body,
                level=NotificationLevel.INFO,
            )

        return order


# ------------------------------------------------------------------
# PollOrderUseCase
# ------------------------------------------------------------------


@dataclass(frozen=True)
class PollOrderInput:
    """PollOrderUseCase への入力。"""

    exchange_order_id: str
    symbol: str


class PollOrderUseCase:
    """取引所から注文の最新状態を取得し DB を更新して OrderEntity を返す。

    約定確認ループや CLI から呼び出す。

    使い方:
        uc = PollOrderUseCase(ccxt_client=client, order_repo=repo)
        order = await uc.run(PollOrderInput(
            exchange_order_id="12345",
            symbol="BTC/USDT",
        ))
    """

    def __init__(
        self,
        ccxt_client: ExchangeClient,
        order_repo: OrderRepository,
    ) -> None:
        self._client = ccxt_client
        self._repo = order_repo

    async def run(self, inp: PollOrderInput) -> OrderEntity:
        raw = await self._client.fetch_order(
            exchange_order_id=inp.exchange_order_id,
            symbol=inp.symbol,
        )

        parsed = ExchangeOrderParser.parse(raw)

        return await self._repo.update_status(
            exchange_order_id=inp.exchange_order_id,
            status=parsed.status,
            **_to_update_kwargs(parsed),
        )


# ------------------------------------------------------------------
# CancelOrderUseCase
# ------------------------------------------------------------------


@dataclass(frozen=True)
class CancelOrderInput:
    """CancelOrderUseCase への入力。"""

    exchange_order_id: str
    symbol: str


class CancelOrderUseCase:
    """未約定注文をキャンセルし DB ステータスを CANCELED に更新する。

    使い方:
        uc = CancelOrderUseCase(ccxt_client=client, order_repo=repo, notifier=notifier)
        order = await uc.run(CancelOrderInput(
            exchange_order_id="12345",
            symbol="BTC/USDT",
        ))
    """

    def __init__(
        self,
        ccxt_client: ExchangeClient,
        order_repo: OrderRepository,
        notifier: NotificationClient | None = None,
    ) -> None:
        self._client = ccxt_client
        self._repo = order_repo
        self._notifier = notifier

    async def run(self, inp: CancelOrderInput) -> OrderEntity:
        await self._client.cancel_order(
            exchange_order_id=inp.exchange_order_id,
            symbol=inp.symbol,
        )

        order = await self._repo.update_status(
            exchange_order_id=inp.exchange_order_id,
            status=OrderStatus.CANCELED,
            closed_at=datetime.now(tz=UTC),
        )

        if self._notifier:
            await self._notifier.send(
                title=f"注文キャンセル: {inp.symbol}",
                body=f"シンボル: {inp.symbol}\nID: {inp.exchange_order_id}",
                level=NotificationLevel.WARN,
            )

        return order


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _to_update_kwargs(parsed: ParsedOrderResponse) -> dict:
    """ParsedOrderResponse の Decimal フィールドを値オブジェクトに変換して dict で返す。

    OrderRepository.update_status() が値オブジェクトを期待するため、
    ここで一括変換する。
    """
    return {
        "filled_amount": Quantity(value=parsed.filled_amount) if parsed.filled_amount else None,
        "avg_fill_price": Price(value=parsed.avg_fill_price) if parsed.avg_fill_price is not None else None,
        "fee": Fee(value=parsed.fee_cost) if parsed.fee_cost is not None else None,
        "fee_currency": Currency(value=parsed.fee_currency) if parsed.fee_currency else None,
        "closed_at": parsed.closed_at,
    }
