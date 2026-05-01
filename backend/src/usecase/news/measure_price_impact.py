"""MeasurePriceImpactUseCase: ニュース後の価格変動を測定してLLM予測精度を検証する。

フロー:
    1. news_price_impact から price_24h_after が未設定のレコードを取得
    2. 各レコードの measured_at（ニュース取得時刻）を基準に1h/4h/24h後のOHLCVを取得
    3. 実際の価格変動方向を計算（閾値: |変動率| > 0.5% → up/down、以下 → flat）
    4. LLM予測（NewsDirection）と比較して prediction_correct を設定
    5. news_price_impact を更新する

このデータが蓄積されることで:
- LLM予測精度のトラッキング
- ソース別・イベント種別別の精度分析
- プロンプト改善の定量的根拠
が得られる。
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.domain.entity.news import NewsPriceImpactEntity
from src.domain.enums.news import ImpactDirection, NewsDirection
from src.domain.ports.news import NewsAnalysisRepository, NewsPriceImpactRepository
from src.domain.ports.trading import OHLCVRepository

# 価格変動率の閾値（0.5% = 0.005）
_DIRECTION_THRESHOLD = Decimal("0.005")


def _calc_direction(price_base: Decimal, price_after: Decimal) -> ImpactDirection:
    """変動率から実際の方向を計算する。"""
    if price_base == 0:
        return ImpactDirection.FLAT
    change_rate = (price_after - price_base) / price_base
    if change_rate > _DIRECTION_THRESHOLD:
        return ImpactDirection.UP
    if change_rate < -_DIRECTION_THRESHOLD:
        return ImpactDirection.DOWN
    return ImpactDirection.FLAT


def _is_correct(predicted: NewsDirection, actual: ImpactDirection) -> bool:
    """LLM予測と実際の方向が一致するか判定する。

    neutral 予測は価格方向を示さないため常に False とする。
    """
    if predicted == NewsDirection.NEUTRAL:
        return False
    if predicted == NewsDirection.BULLISH and actual == ImpactDirection.UP:
        return True
    if predicted == NewsDirection.BEARISH and actual == ImpactDirection.DOWN:
        return True
    return False


class MeasurePriceImpactUseCase:
    """pending な news_price_impact レコードを更新する。"""

    def __init__(
        self,
        impact_repo: NewsPriceImpactRepository,
        analysis_repo: NewsAnalysisRepository,
        ohlcv_repo: OHLCVRepository,
    ) -> None:
        self._impact_repo = impact_repo
        self._analysis_repo = analysis_repo
        self._ohlcv_repo = ohlcv_repo

    async def run(
        self,
        asset_id: int,
        timeframe: str = "1h",
        limit: int = 100,
    ) -> int:
        """未計測レコードを処理して更新件数を返す。

        Args:
            asset_id: 対象アセットID。
            timeframe: OHLCV を取得する時間軸（デフォルト: 1h）。
            limit: 一度に処理するレコード数の上限。

        Returns:
            更新したレコード数。
        """
        pending = await self._impact_repo.find_pending(asset_id=asset_id, limit=limit)
        if not pending:
            return 0

        updated = 0
        now = datetime.now(tz=UTC)

        for record in pending:
            result = await self._process_record(record, asset_id, timeframe, now)
            if result:
                updated += 1

        return updated

    async def _process_record(
        self,
        record: NewsPriceImpactEntity,
        asset_id: int,
        timeframe: str,
        now: datetime,
    ) -> bool:
        """1件の pending レコードを処理する。24h 未経過の場合はスキップ。"""
        base_time = record.measured_at
        elapsed = now - base_time

        # 24時間未経過の場合はまだ処理しない
        if elapsed < timedelta(hours=24):
            return False

        # OHLCV を measured_at ± 25h の範囲で取得
        candles = await self._ohlcv_repo.find(
            asset_id=asset_id,
            timeframe=timeframe,
            since=base_time - timedelta(minutes=5),
            until=base_time + timedelta(hours=25),
        )
        if not candles:
            return False

        # 各時点の価格を取得（measured_at から最も近い終値）
        def price_at(target: datetime) -> Decimal | None:
            best = min(candles, key=lambda c: abs((c.ts - target).total_seconds()), default=None)
            if best and abs((best.ts - target).total_seconds()) < 3600 * 2:
                return best.close.value
            return None

        price_at_news = record.price_at_news
        price_1h = price_at(base_time + timedelta(hours=1))
        price_4h = price_at(base_time + timedelta(hours=4))
        price_24h = price_at(base_time + timedelta(hours=24))

        # 24h価格がなければまだスキップ
        if price_24h is None:
            return False

        actual_direction = _calc_direction(price_at_news, price_24h)

        # LLM予測との比較（news_analysis の direction を取得）
        # find_latest_by_asset では analysis_id 直引きができないため、
        # news_analysis_id から direction を取得する簡易実装
        prediction_correct: bool | None = None
        analyses = await self._analysis_repo.find_latest_by_asset(
            asset_id=asset_id,
            since=base_time - timedelta(minutes=1),
            limit=200,
        )
        analysis = next((a for a in analyses if a.id == record.news_analysis_id), None)
        if analysis:
            prediction_correct = _is_correct(analysis.direction, actual_direction)

        await self._impact_repo.update_prices(
            impact_id=record.id,
            price_1h_after=price_1h,
            price_4h_after=price_4h,
            price_24h_after=price_24h,
            actual_direction=actual_direction,
            prediction_correct=prediction_correct,
        )
        return True
