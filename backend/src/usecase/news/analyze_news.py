"""ニュース分析 UseCase。

LLM 未分析の NormalizedNews を見つけ、LLMClient で TradingSignal を生成して保存する。
プロンプトの構築は NewsAnalysisPromptService に委譲する。
"""

from datetime import UTC, datetime, timedelta

from src.domain.entity.news import NewsAnalysisEntity, TradingSignal
from src.domain.enums.llm_model import ClaudeModel, LLMModel
from src.domain.ports.llm.client import LLMClient
from src.domain.ports.news import NewsAnalysisRepository, NormalizedNewsRepository
from src.domain.ports.notification.client import NotificationClient, NotificationLevel
from src.domain.services.news_analysis_prompt import NewsAnalysisPromptService


class AnalyzeNewsUseCase:
    """LLM 未分析のニュースを LLM で分析し news_analysis に保存する。

    一度に処理する件数を limit で制限することで、長時間実行を防ぐ。
    """

    # confidence がこの閾値以上の場合に Slack 通知する（bullish / bearish のみ）
    HIGH_CONFIDENCE_THRESHOLD = 0.7

    def __init__(
        self,
        llm_client: LLMClient,
        norm_repo: NormalizedNewsRepository,
        analysis_repo: NewsAnalysisRepository,
        model: LLMModel = ClaudeModel.SONNET_4_6,
        notifier: NotificationClient | None = None,
    ) -> None:
        self._llm = llm_client
        self._norm_repo = norm_repo
        self._analysis_repo = analysis_repo
        self._model = model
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
            user_prompt = NewsAnalysisPromptService.build_user_prompt(
                title=news.title,
                summary=news.summary,
                source=news.source_name,
            )
            output = self._llm.completion(
                system_prompt=NewsAnalysisPromptService.SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_format=TradingSignal,
                model=self._model,
            )
            entity = await self._analysis_repo.save(
                news_id=news.id,
                signal=output.result,
                llm_model=self._model,
                strategy_run_id=strategy_run_id,
            )
            results.append(entity)

            # 高信頼度のシグナルを Slack 通知（neutral は除く）
            signal = output.result
            if (
                self._notifier
                and signal.direction != "neutral"
                and signal.confidence >= self.HIGH_CONFIDENCE_THRESHOLD
            ):
                direction_emoji = ":chart_with_upwards_trend:" if signal.direction == "bullish" else ":chart_with_downwards_trend:"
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
