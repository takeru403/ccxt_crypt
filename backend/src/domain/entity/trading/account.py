from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import AccountType


class AccountEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="アカウントの内部ID。")
    exchange_id: int = Field(description="所属する取引所のID。")
    name: str = Field(description="アカウントの識別名（例: 'bybit_main_spot'）。ログやアラートでの表示に使う。")
    account_type: AccountType = Field(
        description="口座種別。戦略が要求する取引形態（現物・先物・信用など）との整合チェックに使う。"
    )
    created_at: datetime = Field(description="アカウントレコードの作成日時。")

    @classmethod
    def from_orm(cls, obj: object) -> AccountEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            exchange_id=obj.exchange_id,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            account_type=obj.account_type,  # type: ignore[attr-defined]
            created_at=obj.created_at,  # type: ignore[attr-defined]
        )
