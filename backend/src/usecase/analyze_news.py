"""ニュース分析 UseCase。

LLM 未分析の NormalizedNews を見つけ、LLMClient で TradingSignal を生成して保存する。
"""

from datetime import UTC, datetime, timedelta

from src.domain.entity.news import NewsAnalysisEntity, TradingSignal
from src.domain.enums.llm_model import ClaudeModel, LLMModel
from src.domain.ports.llm.client import LLMClient
from src.domain.ports.news import NewsAnalysisRepository, NormalizedNewsRepository

_SYSTEM_PROMPT = """\
You are a crypto market analyst. Given a news article, output a structured analysis.

Evaluate:
- direction: price direction (bullish / bearish / neutral)
- confidence: certainty score 0.0–1.0
- novelty: how new is this information (low=rehash, normal=known trend, high=first report)
- market_scope: impact range (single_asset / exchange_specific / macro / regulation)
- event_type: classify the event (regulation / hack_exploit / etf_approval / partnership /
              upgrade_fork / market_general / none)
- reasoning: brief explanation of your judgment (1–3 sentences, English)

Be concise and precise. Do not speculate beyond the article content.
"""


def _build_user_prompt(title: str, summary: str | None, source: str) -> str:
    body = summary or "(no summary provided)"
    return f"Source: {source}\nTitle: {title}\n\nSummary:\n{body}"


class AnalyzeNewsUseCase:
    """LLM 未分析のニュースを LLM で分析し news_analysis に保存する。

    一度に処理する件数を limit で制限することで、長時間実行を防ぐ。
    """

    def __init__(
        self,
        llm_client: LLMClient,
        norm_repo: NormalizedNewsRepository,
        analysis_repo: NewsAnalysisRepository,
        model: LLMModel = ClaudeModel.SONNET_4_6,
    ) -> None:
        self._llm = llm_client
        self._norm_repo = norm_repo
        self._analysis_repo = analysis_repo
        self._model = model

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
            user_prompt = _build_user_prompt(
                title=news.title,
                summary=news.summary,
                source=news.source_name,
            )
            output = self._llm.completion(
                system_prompt=_SYSTEM_PROMPT,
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

        return results
