from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.value_objects import Currency, Fee, Price, Quantity


class TradeEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="約定（フィル）の内部ID。")
    order_id: int = Field(description="紐付く注文のID。OrderEntity と突き合わせて約定進捗を追跡する。")
    exchange_trade_id: str | None = Field(description="取引所側の約定ID。重複取り込み防止の冪等キーとして使う。")
    price: Price = Field(description="この約定の成立価格。1注文が複数の価格で部分約定した場合の個別記録。")
    amount: Quantity = Field(description="この約定の数量。注文の filled_amount への積み上げ元。")
    fee: Fee | None = Field(description="この約定に対する手数料。複数約定の手数料合計でネットコストを正確に算出する。")
    fee_currency: Currency | None = Field(description="手数料の通貨。")
    executed_at: datetime = Field(
        description="約定成立時刻。注文発行からの経過時間（レイテンシ）計測や時間帯分析に使う。"
    )

    @classmethod
    def from_orm(cls, obj: object) -> TradeEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            order_id=obj.order_id,  # type: ignore[attr-defined]
            exchange_trade_id=obj.exchange_trade_id,  # type: ignore[attr-defined]
            price=Price(value=Decimal(str(obj.price))),  # type: ignore[attr-defined]
            amount=Quantity(value=Decimal(str(obj.amount))),  # type: ignore[attr-defined]
            fee=Fee(value=Decimal(str(obj.fee))) if obj.fee is not None else None,  # type: ignore[attr-defined]
            fee_currency=Currency(value=obj.fee_currency) if obj.fee_currency else None,  # type: ignore[attr-defined]
            executed_at=obj.executed_at,  # type: ignore[attr-defined]
        )
