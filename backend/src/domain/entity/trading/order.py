from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import OrderSide, OrderStatus, OrderType
from src.domain.exceptions import OrderNotExecutableError
from src.domain.value_objects import Currency, Fee, Price, Quantity


class OrderEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="注文の内部ID。")
    account_id: int = Field(description="発注したアカウントのID。")
    asset_id: int = Field(description="注文対象アセットのID。")
    exchange_order_id: str | None = Field(description="取引所側の注文ID。キャンセルや状態照会で取引所APIに渡す識別子。")
    side: OrderSide = Field(description="売買の方向（buy / sell）。")
    order_type: OrderType = Field(
        description="注文種別。成行は即時約定を期待し、指値はスリッページを抑制したい場合に使う。"
    )
    status: OrderStatus = Field(
        description="現在の注文状態。戦略ループがポーリングして約定待ち・部分約定・完全約定・キャンセルに応じた次のアクションを決定する起点。"
    )
    amount: Quantity = Field(description="発注数量。")
    price: Price | None = Field(description="指値価格。成行（MARKET）の場合は None。")
    filled_amount: Quantity = Field(
        description="累積約定数量。amount との差が残数量であり、部分約定の追跡や追加発注の判断に使う。"
    )
    avg_fill_price: Price | None = Field(description="平均約定価格。実現損益の計算基準。約定がなければ None。")
    fee: Fee | None = Field(description="支払い済み手数料。コスト計算・純損益算出に加算する。")
    fee_currency: Currency | None = Field(description="手数料の通貨。")
    strategy_run_id: int | None = Field(
        description="紐付く戦略セッションのID。戦略停止時に未約定注文を一括キャンセルする対象の絞り込みに使う。"
    )
    placed_at: datetime = Field(description="注文発行時刻。")
    updated_at: datetime = Field(description="注文状態の最終更新時刻。")
    closed_at: datetime | None = Field(description="約定・キャンセルが確定した時刻。約定までのレイテンシ計測に使う。")

    def is_open(self) -> bool:
        """注文がオープン（未約定）状態かを返す。"""
        return self.status == OrderStatus.OPEN

    def is_filled(self) -> bool:
        """注文が完全約定済みかを返す。"""
        return self.status == OrderStatus.CLOSED

    def is_cancelable(self) -> bool:
        """注文がキャンセル可能な状態かを返す。"""
        return self.status == OrderStatus.OPEN

    def remaining_amount(self) -> Quantity:
        """未約定の残数量を返す。"""
        remaining = max(self.amount.value - self.filled_amount.value, Decimal("0"))
        return Quantity(value=remaining)

    def assert_cancelable(self) -> None:
        """キャンセル不可の場合に OrderNotExecutableError を送出する。"""
        if not self.is_cancelable():
            raise OrderNotExecutableError(order_id=self.id, status=self.status.value)

    @classmethod
    def from_orm(cls, obj: object) -> OrderEntity:
        def to_price(v: object) -> Price | None:
            if v is None:
                return None
            return Price(value=Decimal(str(v)))

        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            account_id=obj.account_id,  # type: ignore[attr-defined]
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            exchange_order_id=obj.exchange_order_id,  # type: ignore[attr-defined]
            side=obj.side,  # type: ignore[attr-defined]
            order_type=obj.order_type,  # type: ignore[attr-defined]
            status=obj.status,  # type: ignore[attr-defined]
            amount=Quantity(value=Decimal(str(obj.amount))),  # type: ignore[attr-defined]
            price=to_price(obj.price),  # type: ignore[attr-defined]
            filled_amount=Quantity(value=Decimal(str(obj.filled_amount))),  # type: ignore[attr-defined]
            avg_fill_price=to_price(obj.avg_fill_price),  # type: ignore[attr-defined]
            fee=Fee(value=Decimal(str(obj.fee))) if obj.fee is not None else None,  # type: ignore[attr-defined]
            fee_currency=Currency(value=obj.fee_currency) if obj.fee_currency else None,  # type: ignore[attr-defined]
            strategy_run_id=obj.strategy_run_id,  # type: ignore[attr-defined]
            placed_at=obj.placed_at,  # type: ignore[attr-defined]
            updated_at=obj.updated_at,  # type: ignore[attr-defined]
            closed_at=obj.closed_at,  # type: ignore[attr-defined]
        )
