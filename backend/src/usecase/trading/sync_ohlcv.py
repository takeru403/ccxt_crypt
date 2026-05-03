"""OHLCV 同期 UseCase。

取引所から差分ローソク足を取得し DB に UPSERT する。
"""

import asyncio
from datetime import datetime

from src.domain.ports.trading import OHLCVRepository
from src.domain.ports.trading.exchange_client import ExchangeClient

# timeframe 文字列 → ミリ秒変換テーブル
_TF_MS: dict[str, int] = {
    "1m": 60_000,
    "3m": 180_000,
    "5m": 300_000,
    "10m": 600_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "2h": 7_200_000,
    "4h": 14_400_000,
    "6h": 21_600_000,
    "8h": 28_800_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
    "1w": 604_800_000,
}


def _tf_to_ms(timeframe: str) -> int:
    if timeframe in _TF_MS:
        return _TF_MS[timeframe]
    raise ValueError(f"未対応の timeframe: {timeframe!r}。対応: {list(_TF_MS)}")


class SyncOHLCVUseCase:
    """指定アセットの OHLCV を取引所から取得して DB に保存する。

    すでに保存済みの最新 ts を起点に差分だけ取得する（全件再取得しない）。
    """

    def __init__(
        self,
        ccxt_client: ExchangeClient,
        ohlcv_repo: OHLCVRepository,
    ) -> None:
        self._ccxt = ccxt_client
        self._ohlcv_repo = ohlcv_repo

    async def run(
        self,
        asset_id: int,
        symbol: str,
        timeframe: str,
        limit: int = 500,
    ) -> int:
        """ローソク足を同期する（差分取得）。

        Returns:
            保存したローソク足の本数。
        """
        latest_ts = await self._ohlcv_repo.find_latest_ts(asset_id, timeframe)
        since_ms = int(latest_ts.timestamp() * 1000) + 1 if latest_ts else None

        candles = await self._ccxt.fetch_ohlcv(
            asset_id=asset_id,
            symbol=symbol,
            timeframe=timeframe,
            since_ms=since_ms,
            limit=limit,
        )
        if candles:
            await self._ohlcv_repo.bulk_save(candles)

        return len(candles)

    async def run_range(
        self,
        asset_id: int,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
        batch_size: int = 1000,
        interval_sec: float = 0.5,
        progress_callback=None,
    ) -> int:
        """指定期間の OHLCV を全件取得して DB に保存する（ページネーションループ）。

        Args:
            asset_id: DB アセット ID。
            symbol: 取引所シンボル（例: "BTC/JPY"）。
            timeframe: 時間軸（例: "1h"）。
            start: 取得開始日時 (UTC)。
            end: 取得終了日時 (UTC)。
            batch_size: 1バッチあたりの取得本数。GMO は並列フェッチするため大きめ推奨（デフォルト 1000）。
            interval_sec: バッチ間のスリープ秒数（レートリミット対策）。
            progress_callback: (fetched: int, total_saved: int) を受け取るコールバック（省略可）。

        Returns:
            合計保存本数。
        """
        tf_ms = _tf_to_ms(timeframe)
        end_ms = int(end.timestamp() * 1000)
        since_ms = int(start.timestamp() * 1000)
        total_saved = 0

        while since_ms < end_ms:
            candles = await self._ccxt.fetch_ohlcv(
                asset_id=asset_id,
                symbol=symbol,
                timeframe=timeframe,
                since_ms=since_ms,
                limit=batch_size,
            )
            if not candles:
                break

            # end を超えた分をトリミング
            candles = [c for c in candles if int(c.ts.timestamp() * 1000) <= end_ms]
            if candles:
                await self._ohlcv_repo.bulk_save(candles)
                total_saved += len(candles)

            if progress_callback:
                progress_callback(len(candles), total_saved)

            # 次バッチの開始点を最終足の次に進める
            last_ts_ms = int(candles[-1].ts.timestamp() * 1000) if candles else since_ms
            since_ms = last_ts_ms + tf_ms

            if since_ms >= end_ms:
                break

            await asyncio.sleep(interval_sec)

        return total_saved
