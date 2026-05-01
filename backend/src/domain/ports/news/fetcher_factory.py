"""NewsFetcherFactory Port。

SyncNewsUseCase が infra 実装（RSSNewsFetcher / MaxunNewsFetcher）に
直接依存するのを防ぐための抽象インターフェース。

インフラ層でこの Protocol を実装し、UseCase にコンストラクタ注入する。
"""

from typing import Protocol

from src.domain.entity.news import ScraperConfigEntity
from src.domain.ports.news.fetcher import NewsFetcher


class NewsFetcherFactory(Protocol):
    """ScraperConfigEntity から適切な NewsFetcher を生成するファクトリ Port。"""

    def create(self, config: ScraperConfigEntity) -> NewsFetcher:
        """fetch_method に応じた NewsFetcher インスタンスを返す。

        Args:
            config: スクレイパー設定エンティティ。fetch_method を参照してフェッチャーを選択する。

        Returns:
            NewsFetcher プロトコルを実装したオブジェクト。
        """
        ...
