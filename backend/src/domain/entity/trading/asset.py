from __future__ import annotations

from decimal import ROUND_DOWN, Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import AssetType
from src.domain.exceptions import AssetNormalizationError
from src.domain.value_objects import Currency, Price, Symbol


class AssetEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="アセットの内部ID。")
    exchange_id: int = Field(description="所属する取引所のID。")
    asset_type: AssetType = Field(
        description="アセットの種別。戦略が暗号現物・先物・株・FXのどれを対象にするか絞り込む際に使う。"
    )
    symbol: Symbol = Field(description="取引所が認識するシンボル（例: 'BTC/USDT'）。発注時にそのまま ccxt API へ渡す。")
    base_asset: Currency | None = Field(
        description="ベース通貨（例: 'BTC'）。売買数量の単位として残高の充足確認に使う。"
    )
    quote_asset: Currency | None = Field(description="クォート通貨（例: 'USDT'）。買い発注時の必要資金計算に使う。")
    tick_size: Price | None = Field(description="価格の最小刻み幅。指値価格を取引所ルールに合わせて丸める際の基準値。")
    lot_size: Price | None = Field(
        description="数量の最小単位。発注数量を切り捨て正規化する際の基準値。約定拒否を防ぐために発注前に使う。"
    )

    # 株式・ETF 向けメタデータ（crypto では None）
    sector_id: int | None = Field(default=None, description="所属セクターのID。sector_definitions テーブルへの参照。")
    country_code: str | None = Field(default=None, description="上場国コード (JP, US など)。")
    currency_code: str | None = Field(default=None, description="取引通貨コード (JPY, USD など)。")

    def normalize_amount(self, amount: Decimal) -> Decimal:
        """lot_size に基づいて発注数量を切り捨て正規化する。

        lot_size が未設定の場合はそのまま返す。
        amount が lot_size 未満の場合は AssetNormalizationError を送出する。
        """
        if self.lot_size is None or self.lot_size.value == Decimal("0"):
            return amount
        lot = self.lot_size.value
        normalized = (amount // lot) * lot
        if normalized <= Decimal("0"):
            raise AssetNormalizationError(
                symbol=self.symbol.value,
                reason=f"正規化後の数量が 0 以下になります (amount={amount}, lot_size={lot})",
            )
        return normalized

    def round_price(self, price: Decimal) -> Decimal:
        """tick_size に基づいて価格を丸める。

        tick_size が未設定の場合はそのまま返す。
        """
        if self.tick_size is None or self.tick_size.value == Decimal("0"):
            return price
        tick = self.tick_size.value
        return (price / tick).quantize(Decimal("1"), rounding=ROUND_DOWN) * tick

    @classmethod
    def from_orm(cls, obj: object) -> AssetEntity:
        def to_price(v: object) -> Price | None:
            if v is None:
                return None
            return Price(value=Decimal(str(v)))

        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            exchange_id=obj.exchange_id,  # type: ignore[attr-defined]
            asset_type=obj.asset_type,  # type: ignore[attr-defined]
            symbol=Symbol(value=obj.symbol),  # type: ignore[attr-defined]
            base_asset=Currency(value=obj.base_asset) if obj.base_asset else None,  # type: ignore[attr-defined]
            quote_asset=Currency(value=obj.quote_asset) if obj.quote_asset else None,  # type: ignore[attr-defined]
            tick_size=to_price(obj.tick_size),  # type: ignore[attr-defined]
            lot_size=to_price(obj.lot_size),  # type: ignore[attr-defined]
            sector_id=obj.sector_id,  # type: ignore[attr-defined]
            country_code=obj.country_code,  # type: ignore[attr-defined]
            currency_code=obj.currency_code,  # type: ignore[attr-defined]
        )
