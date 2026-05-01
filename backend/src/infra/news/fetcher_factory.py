"""NewsFetcherFactory の infra 実装。

domain/ports/news/fetcher_factory.py で定義したポートを実装する。
fetch_method に応じて RSSNewsFetcher / MaxunNewsFetcher を生成して返す。

SyncNewsUseCase はこの Factory をコンストラクタ注入で受け取ることで、
infra 実装クラスへの直接依存を持たなくなる。
"""

from __future__ import annotations

from src.domain.entity.news import ScraperConfigEntity
from src.domain.enums.news import FetchMethod
from src.domain.ports.news.fetcher import NewsFetcher
from src.infra.maxun.client import MaxunClient
from src.infra.maxun.fetcher import MaxunNewsFetcher
from src.infra.rss.fetcher import RSSNewsFetcher


class NewsFetcherFactoryImpl:
    """ScraperConfigEntity の fetch_method に応じた NewsFetcher を生成するファクトリ。"""

    def __init__(self, maxun_client: MaxunClient) -> None:
        self._maxun_client = maxun_client

    def create(self, config: ScraperConfigEntity) -> NewsFetcher:
        """fetch_method に応じた NewsFetcher インスタンスを返す。

        Args:
            config: スクレイパー設定エンティティ。

        Returns:
            RSSNewsFetcher または MaxunNewsFetcher。
        """
        if config.fetch_method == FetchMethod.RSS:
            return RSSNewsFetcher(config=config)
        return MaxunNewsFetcher(client=self._maxun_client, config=config)
