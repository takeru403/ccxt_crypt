"""ニュース分析 UseCase。

LLM 未分析の NormalizedNews を見つけ、NewsAnalyst で TradingSignal を生成して保存する。
"""

from datetime import UTC, datetime, timedelta

from src.domain.entity.news import NewsAnalysisEntity
from src.domain.llm.news_analyst.analyzer import NewsAnalyst
from src.domain.ports.news import NewsAnalysisRepository, NormalizedNewsRepository
from src.domain.ports.notification.client import NotificationClient, NotificationLevel


class AnalyzeNewsUseCase:
    """LLM 未分析のニュースを LLM で分析し news_analysis に保存する。

    一度に処理する件数を limit で制限することで、長時間実行を防ぐ。
    """

    # confidence がこの閾値以上の場合に Slack 通知する（bullish / bearish のみ）
    HIGH_CONFIDENCE_THRESHOLD = 0.7

    def __init__(
        self,
        analyst: NewsAnalyst,
        norm_repo: NormalizedNewsRepository,
        analysis_repo: NewsAnalysisRepository,
        notifier: NotificationClient | None = None,
    ) -> None:
        self._analyst = analyst
        self._norm_repo = norm_repo
        self._analysis_repo = analysis_repo
        self._notifier = notifier

    async def run(
        self,
        asset_id: int,
        since_hours: int = 24,
        limit: int = 20,
        strategy_run_id: int | None = None,
    ) -> list[NewsAnalysisEntity]:
        """未分析ニュースを LLM で分析して保存する。

        Args:
            asset_id: 対象アセット ID。
            since_hours: 何時間前からの記事を対象にするか。
            limit: 最大処理件数（LLM コスト制御）。
            strategy_run_id: 戦略ループ実行 ID。バッチ処理時は None。

        Returns:
            保存した NewsAnalysisEntity のリスト。
        """
        since = datetime.now(tz=UTC) - timedelta(hours=since_hours)
        unanalyzed = await self._norm_repo.find_unanalyzed(asset_id, since)

        results: list[NewsAnalysisEntity] = []
        for news in unanalyzed[:limit]:
            signal = self._analyst.analyze(news)
            entity = await self._analysis_repo.save(
                news_id=news.id,
                signal=signal,
                llm_model=self._analyst.model,
                strategy_run_id=strategy_run_id,
            )
            results.append(entity)

            # 高信頼度のシグナルを Slack 通知（neutral は除く）
            if self._notifier and signal.direction != "neutral" and signal.confidence >= self.HIGH_CONFIDENCE_THRESHOLD:
                direction_emoji = (
                    ":chart_with_upwards_trend:" if signal.direction == "bullish" else ":chart_with_downwards_trend:"
                )
                body = (
                    f"{direction_emoji} 方向: {signal.direction}  信頼度: {signal.confidence:.0%}\n"
                    f"イベント: {signal.event_type}  スコープ: {signal.market_scope}\n"
                    f"根拠: {signal.reasoning}\n"
                    f"ソース: {news.source_name} — {news.title}"
                )
                await self._notifier.send(
                    title=f"高信頼度ニュースシグナル ({signal.direction})",
                    body=body,
                    level=NotificationLevel.WARN if signal.direction == "bearish" else NotificationLevel.INFO,
                )

        return results
