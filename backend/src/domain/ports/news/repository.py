from datetime import datetime
from typing import Protocol

from src.domain.entity.news import (
    NewsAnalysisEntity,
    NormalizedNewsEntity,
    RawNewsEntity,
    RawNewsItem,
    TradingSignal,
)
from src.domain.enums.llm_model import LLMModel


class RawNewsRepository(Protocol):
    """Layer1: raw_news の永続化を担う Port。"""

    async def save(self, item: RawNewsItem) -> RawNewsEntity:
        """RawNewsItem を raw_news テーブルに保存して RawNewsEntity を返す。

        生データを捨てずに保持することで、プロンプト変更・モデル切り替え後の
        再分析を可能にする。
        """
        ...

    async def exists(self, source_name: str, external_id: str) -> bool:
        """source_name + external_id の組み合わせで既に保存済みかを確認する。

        external_id が None の場合は canonical_url での重複チェックを
        NormalizedNewsRepository.exists_by_hash() で行う。
        """
        ...


class NormalizedNewsRepository(Protocol):
    """Layer2: normalized_news の永続化・検索を担う Port。"""

    async def exists_by_hash(self, content_hash: str) -> bool:
        """content_hash で既に正規化済み記事が存在するかを確認する。

        同一イベントを複数ソースが報道している場合の重複排除に使う。
        """
        ...

    async def save(
        self,
        item: RawNewsItem,
        raw_id: int,
        asset_ids: list[int],
        first_seen_at: datetime,
    ) -> NormalizedNewsEntity:
        """RawNewsItem を正規化して normalized_news に保存する。

        Args:
            item: フェッチャーが返した生ニュースアイテム。
            raw_id: 対応する raw_news のID。
            asset_ids: 関連する asset のIDリスト。normalized_news_assets への紐付けに使う。
            first_seen_at: 同一イベントを最初に観測した時刻。
                           event_key で既存レコードが見つかった場合はその時刻を引き継ぐ。
        """
        ...

    async def find_unanalyzed(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NormalizedNewsEntity]:
        """指定アセットに関連する LLM 未分析の記事を ingested_at 降順で返す。

        news_analysis_worker が分析キューを構築する際に呼び出す。
        since は ingested_at 基準（source_published_at ではない）。
        """
        ...

    async def find_recent(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NormalizedNewsEntity]:
        """指定アセットに関連する since 以降の記事を ingested_at 降順で返す。

        signal_service がニュース状態を確認する際に呼び出す。
        since は ingested_at 基準。
        """
        ...


class NewsAnalysisRepository(Protocol):
    """Layer3: news_analysis の永続化・検索を担う Port。"""

    async def save(
        self,
        news_id: int,
        signal: TradingSignal,
        llm_model: LLMModel,
        strategy_run_id: int | None = None,
    ) -> NewsAnalysisEntity:
        """TradingSignal を news_analysis テーブルに保存して NewsAnalysisEntity を返す。

        Args:
            news_id: 分析対象の normalized_news のID。
            signal: LLMClient.completion() が返した TradingSignal。
            llm_model: 使用したモデル名。コスト管理・モデル比較に使う。
            strategy_run_id: 戦略ループからの呼び出し時に渡す。バッチ分析では None。
        """
        ...

    async def find_latest_by_asset(
        self,
        asset_id: int,
        since: datetime,
        limit: int = 20,
    ) -> list[NewsAnalysisEntity]:
        """指定アセットに関連する since 以降の最新分析結果を analyzed_at 降順で返す。

        signal_service が合成センチメントスコアを計算する際に呼び出す。
        since は ingested_at 基準（analyzed_at ではなく元記事の取得時刻）。
        """
        ...
