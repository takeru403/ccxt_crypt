from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import PositionSide
from src.domain.value_objects import Pnl, Price, Quantity


class PositionEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)


    id: int = Field(description="ポジションの内部ID。")
    account_id: int = Field(description="このポジションを保有するアカウントのID。")
    asset_id: int = Field(description="ポジションの対象アセットのID。")
    side: PositionSide = Field(
        description="ポジション方向。FLAT はノーポジションを意味し、エントリー条件評価を開始してよいタイミングの判断に使う。"
    )
    amount: Quantity = Field(description="保有数量。リスク量（notional = amount × 現在価格）の計算に使う。")
    avg_entry_price: Price | None = Field(description="平均取得単価。含み損益の計算基準。ポジションがなければ None。")
    unrealized_pnl: Pnl | None = Field(
        description="含み損益。ストップロスや利確ラインとの比較対象。正が利益、負が損失。最新価格でユースケース層が都度再計算して更新する。"
    )
    updated_at: datetime = Field(
        description="ポジション情報の最終更新時刻。古い情報に基づく誤判断を防ぐ鮮度チェックに使う。"
    )

    def is_flat(self) -> bool:
        """ノーポジション（FLAT）状態かを返す。"""
        return self.side == PositionSide.FLAT

    def notional_value(self, current_price: Decimal) -> Decimal:
        """現在価格に基づくポジションのノーショナル価値（数量 × 現在価格）を返す。"""
        return self.amount.value * current_price

    def unrealized_pnl_ratio(self) -> Decimal | None:
        """含み損益率（unrealized_pnl / entry_notional）を返す。

        avg_entry_price または unrealized_pnl が None の場合は None を返す。
        """
        if self.avg_entry_price is None or self.unrealized_pnl is None:
            return None
        entry_notional = self.amount.value * self.avg_entry_price.value
        if entry_notional == Decimal("0"):
            return None
        return self.unrealized_pnl.value / entry_notional

    @classmethod
    def from_orm(cls, obj: object) -> PositionEntity:
        def to_price(v: object) -> Price | None:
            if v is None:
                return None
            return Price(value=Decimal(str(v)))

        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            account_id=obj.account_id,  # type: ignore[attr-defined]
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            side=obj.side,  # type: ignore[attr-defined]
            amount=Quantity(value=Decimal(str(obj.amount))),  # type: ignore[attr-defined]
            avg_entry_price=to_price(obj.avg_entry_price),  # type: ignore[attr-defined]
            unrealized_pnl=Pnl(value=Decimal(str(obj.unrealized_pnl))) if obj.unrealized_pnl is not None else None,  # type: ignore[attr-defined]
            updated_at=obj.updated_at,  # type: ignore[attr-defined]
        )
