"""取引所クライアントの抽象インターフェース (Port)。

UseCase 層が具体的な取引所クライアント実装（CcxtClient, GmoCoinClient など）に
依存しないよう、このプロトコルに依存する。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol, runtime_checkable

from src.domain.entity.trading import OHLCVEntity
from src.domain.enums.trading import OrderSide, OrderType


@runtime_checkable
class ExchangeClient(Protocol):
    """取引所クライアントが実装すべき非同期インターフェース。"""

    async def fetch_ohlcv(
        self,
        asset_id: int,
        symbol: str,
        timeframe: str,
        since_ms: int | None = None,
        limit: int = 500,
    ) -> list[OHLCVEntity]:
        """指定シンボル・時間軸のOHLCVローソク足を取得する。"""
        ...

    async def fetch_balance(self) -> dict[str, dict[str, float]]:
        """口座の残高情報を通貨ごとに返す。"""
        ...

    async def fetch_positions(self, symbols: list[str] | None = None) -> list[dict]:
        """保有ポジション一覧を返す。symbols 未指定時は全ポジションを返す。"""
        ...

    async def fetch_open_orders(self, symbol: str) -> list[dict]:
        """指定シンボルの未約定注文一覧を返す。"""
        ...

    async def fetch_order(self, exchange_order_id: str, symbol: str) -> dict:
        """取引所注文IDで単一注文の最新状態を取得する。"""
        ...

    async def place_order(
        self,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        amount: Decimal,
        price: Decimal | None = None,
        params: dict | None = None,
    ) -> dict:
        """注文を発注して取引所レスポンスを返す。"""
        ...

    async def cancel_order(self, exchange_order_id: str, symbol: str) -> None:
        """取引所注文IDで注文をキャンセルする。"""
        ...
