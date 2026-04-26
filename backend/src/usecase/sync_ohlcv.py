"""OHLCV 同期 UseCase。

取引所から差分ローソク足を取得し DB に UPSERT する。
"""

from src.domain.ports.trading import OHLCVRepository
from src.infra.crypt.ccxt_client import CcxtClient


class SyncOHLCVUseCase:
    """指定アセットの OHLCV を取引所から取得して DB に保存する。

    すでに保存済みの最新 ts を起点に差分だけ取得する（全件再取得しない）。
    """

    def __init__(
        self,
        ccxt_client: CcxtClient,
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
        """ローソク足を同期する。

        Args:
            asset_id: DB アセット ID。
            symbol: 取引所シンボル（例: "BTC/USDT"）。
            timeframe: 時間軸（例: "1h"）。
            limit: 最大取得本数。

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
