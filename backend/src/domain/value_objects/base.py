from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class StringVO(BaseModel):
    """文字列プリミティブのValue Objectベースクラス。イミュータブル。"""

    model_config = ConfigDict(frozen=True)

    value: str

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.value!r})"


class DecimalVO(BaseModel):
    """Decimalプリミティブのvalue Objectベースクラス。イミュータブル。"""

    model_config = ConfigDict(frozen=True)

    value: Decimal

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.value})"
