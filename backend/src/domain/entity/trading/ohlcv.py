from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.value_objects import Price, Quantity, Timeframe


class OHLCVEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: int = Field(description="対象アセットのID。")
    timeframe: Timeframe = Field(
        description="時間足の種別（例: '1m', '1h', '1d'）。戦略が参照する足を選択する際のキー。"
    )
    ts: datetime = Field(description="ローソク足の開始時刻（UTC）。時系列ソートや重複除去のキーとして使う。")
    open: Price = Field(description="始値。")
    high: Price = Field(description="高値。ブレイクアウト判定や値幅計算に使う。")
    low: Price = Field(description="安値。ブレイクアウト判定や値幅計算に使う。")
    close: Price = Field(description="終値。シグナル判定の主要な入力値。含み損益の簡易更新にも参照する。")
    volume: Quantity = Field(
        description="出来高。流動性フィルタや出来高加重平均価格（VWAP）計算に使う。薄い足では発注を抑制するロジックに参照させる。"
    )

    @classmethod
    def from_orm(cls, obj: object) -> OHLCVEntity:
        def p(v: object) -> Price:
            return Price(value=Decimal(str(v)))

        return cls(
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            timeframe=Timeframe(value=obj.timeframe),  # type: ignore[attr-defined]
            ts=obj.ts,  # type: ignore[attr-defined]
            open=p(obj.open),  # type: ignore[attr-defined]
            high=p(obj.high),  # type: ignore[attr-defined]
            low=p(obj.low),  # type: ignore[attr-defined]
            close=p(obj.close),  # type: ignore[attr-defined]
            volume=Quantity(value=Decimal(str(obj.volume))),  # type: ignore[attr-defined]
        )
