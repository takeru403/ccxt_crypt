from datetime import datetime
from typing import Protocol

from src.domain.entity.news import NewsAnalysisEntity, NewsArticleEntity, RawNewsItem, TradingSignal
from src.domain.enums.llm_model import LLMModel


class NewsArticleRepository(Protocol):
    """ニュース記事の永続化・検索を担うPort。"""

    async def exists(self, source_id: int, external_id: str) -> bool:
        """source_id + external_id の組み合わせで記事が既に保存済みかを確認する。

        重複取得を防ぐため、保存前に必ずこのメソッドで確認する。
        """
        ...

    async def save(
        self,
        item: RawNewsItem,
        source_id: int,
        asset_ids: list[int],
    ) -> NewsArticleEntity:
        """RawNewsItemをDBに保存してNewsArticleEntityを返す。

        Args:
            item: フェッチャーが返した生ニュースアイテム。
            source_id: 保存済みNewsSourceEntityのID。
            asset_ids: 記事に関連するassetのIDリスト。news_article_assetsへの紐付けに使う。
        """
        ...

    async def find_recent(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NewsArticleEntity]:
        """指定アセットに関連する、since以降の記事を新着順で返す。

        LLM分析UseCaseが分析対象記事を収集する際に呼び出す。
        """
        ...

    async def find_unanalyzed(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NewsArticleEntity]:
        """指定アセットに関連する、LLM未分析の記事を返す。

        分析済みの記事に重複してLLMを呼び出すことを防ぐ。
        """
        ...


class NewsAnalysisRepository(Protocol):
    """ニュース分析結果の永続化・検索を担うPort。"""

    async def save(
        self,
        article_id: int,
        signal: TradingSignal,
        llm_model: LLMModel,
        strategy_run_id: int | None = None,
    ) -> NewsAnalysisEntity:
        """TradingSignalをDBに保存してNewsAnalysisEntityを返す。

        Args:
            article_id: 分析対象のNewsArticleEntityのID。
            signal: LLMClient.completion()が返したTradingSignal。
            llm_model: 使用したモデル名。コスト管理・モデル比較に使う。
            strategy_run_id: 戦略ループからの呼び出しの場合に渡す。バッチ分析ではNone。
        """
        ...

    async def find_latest_by_asset(
        self,
        asset_id: int,
        limit: int = 10,
    ) -> list[NewsAnalysisEntity]:
        """指定アセットに関連する最新のニュース分析結果をlimit件返す。

        Strategyがon_tick()でセンチメントを参照する際に呼び出す。
        """
        ...
