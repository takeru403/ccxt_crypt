"""ccxt 注文レスポンスのパーサー。

PlaceOrderUseCase / PollOrderUseCase など複数箇所に散在していた
ccxt レスポンスのパースロジックをここに集約する。

「ccxt の生 dict からドメイン型に変換する」という責務はインフラ層に属するため、
このモジュールに集約することで UseCase 層を ccxt 依存から切り離す。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from src.domain.enums.trading import OrderStatus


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


def _order_closed_at(raw_order: dict) -> datetime | None:
    status = _parse_order_status(raw_order.get("status", ""))
    if status in (OrderStatus.CLOSED, OrderStatus.CANCELED, OrderStatus.EXPIRED):
        ts_ms = raw_order.get("lastUpdateTimestamp") or raw_order.get("timestamp")
        if ts_ms:
            return datetime.fromtimestamp(int(ts_ms) / 1000, tz=UTC)
    return None


@dataclass(frozen=True)
class ParsedOrderResponse:
    """ccxt 注文レスポンスから抽出したドメイン値のコンテナ。"""

    exchange_order_id: str
    status: OrderStatus
    filled_amount: Decimal
    avg_fill_price: Decimal | None
    fee_cost: Decimal | None
    fee_currency: str | None
    closed_at: datetime | None


class ExchangeOrderParser:
    """ccxt の注文レスポンス dict をドメイン値に変換するインフラサービス。"""

    @staticmethod
    def parse(raw: dict) -> ParsedOrderResponse:
        """ccxt の注文レスポンスをパースして ParsedOrderResponse を返す。

        Args:
            raw: ccxt place_order / fetch_order が返す dict。

        Returns:
            ドメイン値に変換済みの ParsedOrderResponse。
        """
        exchange_order_id: str = raw["id"]
        status = _parse_order_status(raw.get("status", "open"))
        filled_amount = _to_decimal(raw.get("filled")) or Decimal("0")
        avg_fill_price = _to_decimal(raw.get("average"))
        fee_info = raw.get("fee") or {}
        fee_cost = _to_decimal(fee_info.get("cost"))
        fee_currency: str | None = fee_info.get("currency") or None
        closed_at = _order_closed_at(raw)

        return ParsedOrderResponse(
            exchange_order_id=exchange_order_id,
            status=status,
            filled_amount=filled_amount,
            avg_fill_price=avg_fill_price,
            fee_cost=fee_cost,
            fee_currency=fee_currency,
            closed_at=closed_at,
        )


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
