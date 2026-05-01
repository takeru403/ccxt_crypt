"""PostgreSQL ENUM 型のカラム定義ヘルパー。

SQLAlchemy のデフォルトは Enum メンバーの name（大文字）を DB 値として使うが、
DB スキーマは enum の value（小文字）で作成されているため、
values_callable で value を使うよう統一する。
"""

from enum import Enum as PyEnum
from typing import TypeVar

from sqlalchemy import Enum as SAEnum

E = TypeVar("E", bound=PyEnum)


def pg_enum[E: PyEnum](enum_cls: type[E], name: str, **kwargs) -> SAEnum:
    """PostgreSQL native ENUM カラム型を返す。

    DB 値は enum_cls の `.value`（文字列）を使う。
    """
    return SAEnum(
        enum_cls,
        values_callable=lambda x: [e.value for e in x],
        name=name,
        create_type=False,  # 型の作成は Alembic migration で手動管理する
        **kwargs,
    )
