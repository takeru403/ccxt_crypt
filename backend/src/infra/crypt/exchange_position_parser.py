"""ccxt ポジションレスポンスのパーサー。

sync_positions.py で CcxtClient.parse_position_side() を直接呼び出していた
パースロジックをここに集約する。ExchangeOrderParser と対になるインフラサービス。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from src.domain.enums.trading import PositionSide


@dataclass(frozen=True)
class ParsedPositionResponse:
    """ccxt ポジションレスポンスから抽出したドメイン値のコンテナ。"""

    symbol: str
    side: PositionSide
    amount: Decimal
    avg_entry_price: Decimal | None
    unrealized_pnl: Decimal | None


class ExchangePositionParser:
    """ccxt のポジションレスポンス dict をドメイン値に変換するインフラサービス。"""

    _SIDE_MAP: dict[str, PositionSide] = {
        "long": PositionSide.LONG,
        "short": PositionSide.SHORT,
        "both": PositionSide.FLAT,
    }

    @classmethod
    def parse(cls, raw: dict) -> ParsedPositionResponse | None:
        """ccxt のポジションレスポンスをパースして ParsedPositionResponse を返す。

        symbol が取得できない場合は None を返す（スキップ対象）。

        Args:
            raw: ccxt fetch_positions() が返す dict の 1 要素。

        Returns:
            ドメイン値に変換済みの ParsedPositionResponse。symbol 未設定の場合は None。
        """
        symbol: str = raw.get("symbol") or ""
        if not symbol:
            return None

        side_raw = raw.get("side") or ""
        side = cls._SIDE_MAP.get(side_raw.lower(), PositionSide.FLAT)

        amount = _to_decimal(raw.get("contracts")) or Decimal("0")
        avg_entry_price = _to_decimal(raw.get("entryPrice"))
        unrealized_pnl = _to_decimal(raw.get("unrealizedPnl"))

        return ParsedPositionResponse(
            symbol=symbol,
            side=side,
            amount=amount,
            avg_entry_price=avg_entry_price,
            unrealized_pnl=unrealized_pnl,
        )

    @classmethod
    def parse_all(cls, raw_positions: list[dict]) -> list[ParsedPositionResponse]:
        """ccxt fetch_positions() の返り値を一括パースする。

        symbol が取得できない要素はスキップされる。
        """
        results = []
        for raw in raw_positions:
            parsed = cls.parse(raw)
            if parsed is not None:
                results.append(parsed)
        return results


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
