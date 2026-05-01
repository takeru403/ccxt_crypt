from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.exceptions import InsufficientBalanceError
from src.domain.value_objects import Currency, Quantity


class BalanceEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="残高スナップショットの内部ID。")
    account_id: int = Field(description="残高が属するアカウントのID。")
    currency: Currency = Field(description="残高の通貨（例: 'USDT', 'BTC'）。発注に必要な通貨との照合に使う。")
    total: Quantity = Field(description="総残高（free + used）。")
    free: Quantity = Field(
        description="拘束されていない発注可能残高。新規発注前の充足確認（発注予定額 ≤ free）の主要チェック対象。"
    )
    used: Quantity = Field(description="未約定注文などに拘束されている残高。過剰発注防止のために参照する。")
    recorded_at: datetime = Field(
        description="残高取得時刻。スナップショットの鮮度判定に使い、古い情報での誤発注を防ぐ。"
    )

    def has_sufficient_free_balance(self, amount: Decimal) -> bool:
        """発注可能残高が amount 以上あるかを返す。"""
        return self.free.value >= amount

    def assert_sufficient_free_balance(self, amount: Decimal) -> None:
        """発注可能残高が不足している場合に InsufficientBalanceError を送出する。"""
        if not self.has_sufficient_free_balance(amount):
            raise InsufficientBalanceError(
                required=amount,
                available=self.free.value,
                currency=self.currency.value,
            )

    @classmethod
    def from_orm(cls, obj: object) -> BalanceEntity:
        def q(v: object) -> Quantity:
            return Quantity(value=Decimal(str(v)))

        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            account_id=obj.account_id,  # type: ignore[attr-defined]
            currency=Currency(value=obj.currency),  # type: ignore[attr-defined]
            total=q(obj.total),  # type: ignore[attr-defined]
            free=q(obj.free),  # type: ignore[attr-defined]
            used=q(obj.used),  # type: ignore[attr-defined]
            recorded_at=obj.recorded_at,  # type: ignore[attr-defined]
        )
