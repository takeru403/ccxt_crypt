"""GMO Coin REST API クライアント。

ccxt が GMO Coin に未対応のため、Public/Private REST API を直接呼び出す独自実装。

認証仕様 (HMAC-SHA256):
  text      = timestamp + method.upper() + path + body
  signature = hmac(secret, text, sha256).hexdigest()
  Headers:
    API-KEY       : api_key
    API-TIMESTAMP : unix timestamp ms (str)
    API-SIGN      : signature

レスポンスは ccxt 互換の dict に正規化して返す。
これにより ExchangeOrderParser / ExchangePositionParser を変更なしで使用できる。
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from types import TracebackType
from typing import Any

import aiohttp

from src.domain.entity.trading import OHLCVEntity
from src.domain.enums.trading import OrderSide, OrderStatus, OrderType, PositionSide
from src.domain.value_objects import Price, Quantity, Timeframe

_JST = timezone(timedelta(hours=9))
_PUBLIC_BASE = "https://api.coin.z.com/public"
_PRIVATE_BASE = "https://api.coin.z.com/private"

# 内部 timeframe → GMO interval パラメータ
_TF_TO_GMO: dict[str, str] = {
    "1m": "1min",
    "5m": "5min",
    "10m": "10min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1hour",
    "4h": "4hour",
    "8h": "8hour",
    "12h": "12hour",
    "1d": "1day",
    "1w": "1week",
    "1M": "1month",
}

# timeframe → ミリ秒
_TF_MS: dict[str, int] = {
    "1m": 60_000,
    "5m": 300_000,
    "10m": 600_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "8h": 28_800_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
    "1w": 604_800_000,
    "1M": 2_592_000_000,
}

# 年単位の date パラメータを使う GMO interval
_YEARLY_INTERVALS = frozenset({"1day", "1week", "1month"})

# GMO status → ccxt status（ExchangeOrderParser が ccxt 文字列を期待するため）
_GMO_STATUS_TO_CCXT = {
    "ORDERED": "open",
    "MODIFYING": "open",
    "WAITING": "open",
    "EXECUTED": "closed",
    "EXPIRED": "expired",
    "CANCELED": "canceled",
}


def _gmo_symbol(symbol: str) -> str:
    """'BTC/JPY' → 'BTC'  (GMO スポット symbol)"""
    return symbol.split("/")[0] if "/" in symbol else symbol


def _date_param(dt: datetime, gmo_interval: str) -> str:
    """UTC datetime → GMO の date パラメータ文字列 (JST 基準)"""
    jst = dt.astimezone(_JST)
    return jst.strftime("%Y") if gmo_interval in _YEARLY_INTERVALS else jst.strftime("%Y%m%d")


def _collect_dates(since_ms: int, end_ms: int, gmo_interval: str) -> list[str]:
    """since_ms から end_ms までに含まれる GMO date パラメータの一覧を返す（重複なし・昇順）。"""
    dates: list[str] = []
    seen: set[str] = set()
    current_dt = datetime.fromtimestamp(since_ms / 1000, tz=UTC)
    end_dt = datetime.fromtimestamp(end_ms / 1000, tz=UTC)
    while current_dt <= end_dt:
        date_str = _date_param(current_dt, gmo_interval)
        if date_str not in seen:
            seen.add(date_str)
            dates.append(date_str)
        if gmo_interval in _YEARLY_INTERVALS:
            try:
                current_dt = current_dt.replace(year=current_dt.year + 1)
            except ValueError:
                break
        else:
            current_dt += timedelta(days=1)
    return dates


def _parse_ts_ms(ts_str: str | None) -> int | None:
    """GMO の ISO 8601 timestamp → Unix ミリ秒"""
    if not ts_str:
        return None
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


class GmoCoinClient:
    """GMO Coin REST API 非同期クライアント。

    レスポンスを ccxt 互換 dict に正規化して返すため、
    既存の ExchangeOrderParser / ExchangePositionParser をそのまま利用できる。

    使い方:
        async with GmoCoinClient(api_key, api_secret) as client:
            candles = await client.fetch_ohlcv(asset_id=1, symbol="BTC/JPY", timeframe="1h")
    """

    def __init__(self, api_key: str = "", api_secret: str = "") -> None:
        self._api_key = api_key
        self._api_secret = api_secret
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> GmoCoinClient:
        self._session = aiohttp.ClientSession()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._session:
            await self._session.close()

    # ------------------------------------------------------------------
    # OHLCV (public)
    # ------------------------------------------------------------------

    async def fetch_ohlcv(
        self,
        asset_id: int,
        symbol: str,
        timeframe: str,
        since_ms: int | None = None,
        limit: int = 500,
    ) -> list[OHLCVEntity]:
        """GMO Coin からローソク足を取得して OHLCVEntity のリストを返す。

        GMO の klines API は日付単位で取得するため、since_ms と limit から
        必要な日付一覧を計算し、asyncio.Semaphore で並列フェッチする。
        同時リクエスト数は _FETCH_CONCURRENCY で制御（デフォルト 5）。
        """
        gmo_sym = _gmo_symbol(symbol)
        gmo_tf = _TF_TO_GMO.get(timeframe)
        if gmo_tf is None:
            raise ValueError(f"GMO Coin 非対応の timeframe: {timeframe!r}。対応: {list(_TF_TO_GMO)}")

        tf_ms = _TF_MS.get(timeframe, 3_600_000)
        if since_ms is None:
            since_ms = int(datetime.now(UTC).timestamp() * 1000) - limit * tf_ms

        # limit 本分の時間スパンに収まる日付一覧を事前計算（過多になっても :limit でトリム）
        end_ms = min(since_ms + limit * tf_ms, int(datetime.now(UTC).timestamp() * 1000))
        dates = _collect_dates(since_ms, end_ms, gmo_tf)

        # 並列フェッチ
        all_rows = await self._fetch_dates_parallel(gmo_sym, gmo_tf, dates)

        # since_ms 以降のデータに絞り込んでソート
        all_rows = [r for r in all_rows if int(r["openTime"]) >= since_ms]
        all_rows.sort(key=lambda r: int(r["openTime"]))

        tf_obj = Timeframe(value=timeframe)
        return [
            OHLCVEntity(
                asset_id=asset_id,
                timeframe=tf_obj,
                ts=datetime.fromtimestamp(int(r["openTime"]) / 1000, tz=UTC),
                open=Price(value=Decimal(r["open"])),
                high=Price(value=Decimal(r["high"])),
                low=Price(value=Decimal(r["low"])),
                close=Price(value=Decimal(r["close"])),
                volume=Quantity(value=Decimal(r["volume"])),
            )
            for r in all_rows[:limit]
        ]

    _FETCH_CONCURRENCY: int = 5  # 同時 HTTP リクエスト上限

    async def _fetch_dates_parallel(self, symbol: str, interval: str, dates: list[str]) -> list[dict]:
        """日付リストを asyncio.Semaphore で並列フェッチして生行リストを返す。"""
        sem = asyncio.Semaphore(self._FETCH_CONCURRENCY)

        async def fetch_one(date_str: str) -> list[dict]:
            async with sem:
                return await self._fetch_klines(symbol, interval, date_str)

        results = await asyncio.gather(*[fetch_one(d) for d in dates])
        return [row for rows in results for row in rows]

    async def _fetch_klines(self, symbol: str, interval: str, date: str) -> list[dict]:
        """GMO の /public/v1/klines を 1 リクエスト発行して生データを返す。"""
        assert self._session is not None
        url = f"{_PUBLIC_BASE}/v1/klines"
        params = {"symbol": symbol, "interval": interval, "date": date}
        async with self._session.get(url, params=params) as resp:
            body: dict = await resp.json(content_type=None)
        if body.get("status") != 0:
            return []
        return body.get("data", []) or []

    # ------------------------------------------------------------------
    # 残高 (private)
    # ------------------------------------------------------------------

    async def fetch_balance(self) -> dict[str, dict[str, float]]:
        """GMO から残高を取得して ccxt 互換形式で返す。

        Returns:
            {currency: {total, free, used}} — 残高 > 0 の通貨のみ。
        """
        body = await self._private_get("/v1/account/assets")
        result: dict[str, dict[str, float]] = {}
        for item in body.get("data", []) or []:
            sym = item.get("symbol", "")
            total = float(item.get("amount", 0) or 0)
            free = float(item.get("available", 0) or 0)
            if total > 0:
                result[sym] = {"total": total, "free": free, "used": total - free}
        return result

    # ------------------------------------------------------------------
    # ポジション (private, レバレッジ向け)
    # ------------------------------------------------------------------

    async def fetch_positions(self, symbols: list[str] | None = None) -> list[dict]:
        """レバレッジポジションを ccxt 互換形式で取得する。

        スポット口座には概念が存在しないため空リストを返す。
        symbols が指定された場合はレバレッジシンボル（例: BTC_JPY）として問い合わせる。
        """
        if not symbols:
            return []
        result: list[dict] = []
        for sym in symbols:
            # スポットシンボル "BTC/JPY" → レバレッジ "BTC_JPY"
            gmo_sym = _gmo_symbol(sym) + "_JPY"
            body = await self._private_get("/v1/openPositions", params={"symbol": gmo_sym})
            for p in (body.get("data") or {}).get("list", []) or []:
                if float(p.get("size", 0) or 0) > 0:
                    # ccxt 互換 dict に変換
                    result.append(
                        {
                            "symbol": sym,
                            "side": p.get("side", "").lower(),
                            "contracts": float(p.get("size", 0) or 0),
                            "entryPrice": float(p.get("price", 0) or 0) or None,
                            "unrealizedPnl": float(p.get("lossGain", 0) or 0) or None,
                        }
                    )
        return result

    # ------------------------------------------------------------------
    # 注文照会 (private)
    # ------------------------------------------------------------------

    async def fetch_open_orders(self, symbol: str) -> list[dict]:
        """未約定注文を ccxt 互換形式で返す。"""
        gmo_sym = _gmo_symbol(symbol)
        body = await self._private_get("/v1/activeOrders", params={"symbol": gmo_sym})
        orders = (body.get("data") or {}).get("list", []) or []
        return [self._normalize_order(o) for o in orders]

    async def fetch_order(self, exchange_order_id: str, symbol: str) -> dict:
        """注文の最新状態を ccxt 互換形式で返す。"""
        body = await self._private_get("/v1/orders", params={"orderId": exchange_order_id})
        orders = (body.get("data") or {}).get("list", []) or []
        if not orders:
            raise ValueError(f"注文が見つかりません: {exchange_order_id}")
        return self._normalize_order(orders[0])

    # ------------------------------------------------------------------
    # 注文発行 (private)
    # ------------------------------------------------------------------

    async def place_order(
        self,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        amount: Decimal,
        price: Decimal | None = None,
        params: dict | None = None,
    ) -> dict:
        """注文を発行して ccxt 互換形式のレスポンスを返す。"""
        gmo_sym = _gmo_symbol(symbol)
        exec_type_map = {
            OrderType.MARKET: "MARKET",
            OrderType.LIMIT: "LIMIT",
            OrderType.STOP: "STOP",
            OrderType.STOP_LIMIT: "STOP",
        }
        payload: dict[str, Any] = {
            "symbol": gmo_sym,
            "side": side.value.upper(),
            "executionType": exec_type_map.get(order_type, "MARKET"),
            "size": str(amount),
        }
        if price is not None and order_type != OrderType.MARKET:
            payload["price"] = str(int(price))
        if params:
            payload.update(params)

        body = await self._private_post("/v1/order", payload)
        order_id = str(body.get("data", ""))

        # ccxt 互換 dict を返す
        return {
            "id": order_id,
            "status": "open",
            "filled": 0.0,
            "average": None,
            "fee": {"cost": None, "currency": "JPY"},
            "timestamp": int(time.time() * 1000),
            "lastUpdateTimestamp": None,
        }

    async def cancel_order(self, exchange_order_id: str, symbol: str) -> None:
        """注文をキャンセルする。"""
        await self._private_delete("/v1/cancelOrder", {"orderId": int(exchange_order_id)})

    # ------------------------------------------------------------------
    # CcxtClient 互換の静的メソッド群
    # (ExchangeOrderParser / ExchangePositionParser から呼ばれる)
    # ------------------------------------------------------------------

    @staticmethod
    def parse_order_status(raw: str) -> OrderStatus:
        mapping = {
            "open": OrderStatus.OPEN,
            "closed": OrderStatus.CLOSED,
            "canceled": OrderStatus.CANCELED,
            "cancelled": OrderStatus.CANCELED,
            "rejected": OrderStatus.REJECTED,
            "expired": OrderStatus.EXPIRED,
        }
        return mapping.get(raw.lower(), OrderStatus.OPEN)

    @staticmethod
    def parse_order_side(raw: str) -> OrderSide:
        return OrderSide.BUY if raw.lower() == "buy" else OrderSide.SELL

    @staticmethod
    def parse_order_type(raw: str) -> OrderType:
        mapping = {
            "market": OrderType.MARKET,
            "limit": OrderType.LIMIT,
            "stop": OrderType.STOP,
            "stop_limit": OrderType.STOP_LIMIT,
        }
        return mapping.get(raw.lower(), OrderType.MARKET)

    @staticmethod
    def parse_position_side(raw_side: str) -> PositionSide:
        return {
            "long": PositionSide.LONG,
            "short": PositionSide.SHORT,
        }.get(raw_side.lower(), PositionSide.FLAT)

    @staticmethod
    def order_closed_at(raw_order: dict) -> datetime | None:
        status_str = raw_order.get("status", "")
        status = GmoCoinClient.parse_order_status(status_str)
        if status in (OrderStatus.CLOSED, OrderStatus.CANCELED, OrderStatus.EXPIRED):
            ts_ms = raw_order.get("lastUpdateTimestamp") or raw_order.get("timestamp")
            if ts_ms:
                return datetime.fromtimestamp(int(ts_ms) / 1000, tz=UTC)
        return None

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_order(raw: dict) -> dict:
        """GMO 注文 dict → ccxt 互換 dict"""
        gmo_status = raw.get("status", "ORDERED")
        ccxt_status = _GMO_STATUS_TO_CCXT.get(gmo_status.upper(), "open")
        ts_ms = _parse_ts_ms(raw.get("timestamp"))
        return {
            "id": str(raw.get("orderId", "")),
            "status": ccxt_status,
            "filled": float(raw.get("executedSize", "0") or "0"),
            "average": float(raw.get("price", "0") or "0") or None,
            "fee": {"cost": None, "currency": "JPY"},
            "timestamp": ts_ms,
            "lastUpdateTimestamp": ts_ms,
        }

    def _sign(self, timestamp: str, method: str, path: str, body: str = "") -> str:
        text = timestamp + method.upper() + path + body
        return hmac.new(self._api_secret.encode(), text.encode(), hashlib.sha256).hexdigest()

    def _auth_headers(self, method: str, path: str, body: str = "") -> dict[str, str]:
        ts = str(int(time.time() * 1000))
        return {
            "API-KEY": self._api_key,
            "API-TIMESTAMP": ts,
            "API-SIGN": self._sign(ts, method, path, body),
            "Content-Type": "application/json",
        }

    async def _private_get(self, path: str, params: dict | None = None) -> dict:
        assert self._session is not None
        headers = self._auth_headers("GET", path)
        async with self._session.get(_PRIVATE_BASE + path, headers=headers, params=params) as resp:
            return await resp.json(content_type=None)

    async def _private_post(self, path: str, payload: dict) -> dict:
        assert self._session is not None
        body_str = json.dumps(payload)
        headers = self._auth_headers("POST", path, body_str)
        async with self._session.post(_PRIVATE_BASE + path, headers=headers, data=body_str) as resp:
            return await resp.json(content_type=None)

    async def _private_delete(self, path: str, payload: dict) -> dict:
        assert self._session is not None
        body_str = json.dumps(payload)
        headers = self._auth_headers("DELETE", path, body_str)
        async with self._session.delete(_PRIVATE_BASE + path, headers=headers, data=body_str) as resp:
            return await resp.json(content_type=None)
