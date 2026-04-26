from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import TracebackType

import ccxt.async_support as ccxt

from src.config.app_config import ExchangeConfig
from src.domain.entity.trading import OHLCVEntity
from src.domain.enums.trading import (
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
)
from src.domain.value_objects import Price, Quantity, Timeframe


def _to_price(v: float | None) -> Price | None:
    if v is None:
        return None
    return Price(value=Decimal(str(v)))


def _to_quantity(v: float) -> Quantity:
    return Quantity(value=Decimal(str(v)))


def _parse_order_status(raw: str) -> OrderStatus:
    mapping: dict[str, OrderStatus] = {
        "open": OrderStatus.OPEN,
        "closed": OrderStatus.CLOSED,
        "canceled": OrderStatus.CANCELED,
        "cancelled": OrderStatus.CANCELED,
        "rejected": OrderStatus.REJECTED,
        "expired": OrderStatus.EXPIRED,
    }
    return mapping.get(raw.lower(), OrderStatus.OPEN)


def _parse_order_side(raw: str) -> OrderSide:
    return OrderSide.BUY if raw.lower() == "buy" else OrderSide.SELL


def _parse_order_type(raw: str) -> OrderType:
    mapping: dict[str, OrderType] = {
        "market": OrderType.MARKET,
        "limit": OrderType.LIMIT,
        "stop": OrderType.STOP,
        "stop_limit": OrderType.STOP_LIMIT,
        "stop-limit": OrderType.STOP_LIMIT,
    }
    return mapping.get(raw.lower(), OrderType.MARKET)


def _parse_position_side(raw: str) -> PositionSide:
    mapping: dict[str, PositionSide] = {
        "long": PositionSide.LONG,
        "short": PositionSide.SHORT,
        "both": PositionSide.FLAT,
    }
    return mapping.get(raw.lower(), PositionSide.FLAT)


def _ts_to_datetime(ts_ms: int | None) -> datetime | None:
    if ts_ms is None:
        return None
    return datetime.fromtimestamp(ts_ms / 1000, tz=UTC)


class CcxtClient:
    """ccxt を用いた取引所接続クライアント。

    非同期コンテキストマネージャとして使う:
        async with CcxtClient(config) as client:
            candles = await client.fetch_ohlcv(asset_id=1, symbol="BTC/USDT", ...)
    """

    def __init__(self, config: ExchangeConfig) -> None:
        self._config = config
        self._exchange: ccxt.bybit = ccxt.bybit(
            {
                "apiKey": config.bybit_api_key,
                "secret": config.bybit_secret,
                "enableRateLimit": True,
                "options": {"defaultType": "spot"},
            }
        )
        if config.sandbox:
            self._exchange.set_sandbox_mode(True)

    async def __aenter__(self) -> CcxtClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._exchange.close()

    # ------------------------------------------------------------------
    # OHLCV
    # ------------------------------------------------------------------

    async def fetch_ohlcv(
        self,
        asset_id: int,
        symbol: str,
        timeframe: str,
        since_ms: int | None = None,
        limit: int = 500,
    ) -> list[OHLCVEntity]:
        """取引所からローソク足を取得して OHLCVEntity のリストを返す。

        Args:
            asset_id: DB のアセット ID（OHLCVEntity に埋め込む）。
            symbol: 取引所シンボル（例: "BTC/USDT"）。
            timeframe: 時間軸（例: "1m", "1h", "1d"）。
            since_ms: 取得開始時刻（Unix ミリ秒）。None なら最新 limit 本。
            limit: 最大取得本数。
        """
        raw: list[list] = await self._exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            since=since_ms,
            limit=limit,
        )
        tf = Timeframe(value=timeframe)
        return [
            OHLCVEntity(
                asset_id=asset_id,
                timeframe=tf,
                ts=datetime.fromtimestamp(row[0] / 1000, tz=UTC),
                open=Price(value=Decimal(str(row[1]))),
                high=Price(value=Decimal(str(row[2]))),
                low=Price(value=Decimal(str(row[3]))),
                close=Price(value=Decimal(str(row[4]))),
                volume=Quantity(value=Decimal(str(row[5]))),
            )
            for row in raw
        ]

    # ------------------------------------------------------------------
    # 残高
    # ------------------------------------------------------------------

    async def fetch_balance(self) -> dict[str, dict[str, float]]:
        """取引所から残高を取得する。

        Returns:
            {currency: {total, free, used}} の辞書。
            total > 0 の通貨のみ含む。
        """
        raw = await self._exchange.fetch_balance()
        result: dict[str, dict[str, float]] = {}
        for currency, total in (raw.get("total") or {}).items():
            if total and total > 0:
                result[currency] = {
                    "total": float(total),
                    "free": float((raw.get("free") or {}).get(currency) or 0),
                    "used": float((raw.get("used") or {}).get(currency) or 0),
                }
        return result

    # ------------------------------------------------------------------
    # ポジション
    # ------------------------------------------------------------------

    async def fetch_positions(self, symbols: list[str] | None = None) -> list[dict]:
        """取引所からポジション一覧を取得する（先物向け）。

        Returns:
            ccxt の生ポジション dict のリスト。
            各 dict には以下のキーが含まれる:
              symbol, side, contracts, entryPrice, unrealizedPnl, ...
        """
        raw: list[dict] = await self._exchange.fetch_positions(symbols)
        return [p for p in raw if (p.get("contracts") or 0) > 0]

    def parse_position_side(self, raw_side: str) -> PositionSide:
        return _parse_position_side(raw_side)

    # ------------------------------------------------------------------
    # 注文
    # ------------------------------------------------------------------

    async def fetch_open_orders(self, symbol: str) -> list[dict]:
        """指定シンボルの未約定注文を取得する。

        Returns:
            ccxt の生注文 dict のリスト。
        """
        return await self._exchange.fetch_open_orders(symbol)

    async def fetch_order(self, exchange_order_id: str, symbol: str) -> dict:
        """単一注文の最新状態を取得する。"""
        return await self._exchange.fetch_order(exchange_order_id, symbol)

    async def place_order(
        self,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        amount: Decimal,
        price: Decimal | None = None,
        params: dict | None = None,
    ) -> dict:
        """注文を発行する。

        Returns:
            ccxt の生レスポンス dict。
            exchange_order_id は raw["id"] から取得する。
        """
        ccxt_type = order_type.value.lower().replace("_", "")
        ccxt_side = side.value.lower()
        ccxt_params = params or {}

        return await self._exchange.create_order(
            symbol,
            ccxt_type,
            ccxt_side,
            float(amount),
            float(price) if price is not None else None,
            ccxt_params,
        )

    async def cancel_order(self, exchange_order_id: str, symbol: str) -> None:
        """注文をキャンセルする。"""
        await self._exchange.cancel_order(exchange_order_id, symbol)

    # ------------------------------------------------------------------
    # ccxt レスポンスのパース補助
    # ------------------------------------------------------------------

    @staticmethod
    def parse_order_status(raw: str) -> OrderStatus:
        return _parse_order_status(raw)

    @staticmethod
    def parse_order_side(raw: str) -> OrderSide:
        return _parse_order_side(raw)

    @staticmethod
    def parse_order_type(raw: str) -> OrderType:
        return _parse_order_type(raw)

    @staticmethod
    def order_closed_at(raw_order: dict) -> datetime | None:
        """約定・キャンセル確定時刻を返す。"""
        status = _parse_order_status(raw_order.get("status", ""))
        if status in (OrderStatus.CLOSED, OrderStatus.CANCELED, OrderStatus.EXPIRED):
            return _ts_to_datetime(raw_order.get("lastUpdateTimestamp") or raw_order.get("timestamp"))
        return None
