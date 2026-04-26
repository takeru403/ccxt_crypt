from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import MarketType


class ExchangeEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="取引所の内部ID。")
    name: str = Field(
        description="ccxt が識別子として使う取引所名（例: 'bybit', 'binance'）。発注・残高取得時にccxtクライアントの生成キーとして使う。"
    )
    market_type: MarketType = Field(
        description="この取引所が扱う市場の種別。戦略が対象市場に対応しているか判定する際に参照する。"
    )
    is_sandbox: bool = Field(
        description="True のとき発注・キャンセル等の副作用操作はサンドボックスに向ける。ユースケース層でサンドボックス判定のガードとして参照する。"
    )
    created_at: datetime = Field(description="取引所レコードの作成日時。")

    @classmethod
    def from_orm(cls, obj: object) -> ExchangeEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            market_type=obj.market_type,  # type: ignore[attr-defined]
            is_sandbox=obj.is_sandbox,  # type: ignore[attr-defined]
            created_at=obj.created_at,  # type: ignore[attr-defined]
        )
