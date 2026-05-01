"""SyncNewsUseCase: アクティブなスクレイパー設定を走査してニュースを取得・保存する。

フロー:
    1. scraper_configs から is_active=True の設定を全件取得
    2. NewsFetcherFactory で fetch_method に応じた Fetcher を生成して FetchNewsUseCase を実行
    3. last_run_at を更新する

source_name を指定した場合は該当ソースのみ実行する（デバッグ・部分実行用）。
"""

from datetime import UTC, datetime

from src.domain.ports.news import (
    NewsFetcherFactory,
    NormalizedNewsRepository,
    RawNewsRepository,
    ScraperConfigRepository,
)
from src.domain.ports.trading import AssetRepository
from src.usecase.news.fetch_news import FetchNewsUseCase


class SyncNewsUseCase:
    """設定済みスクレイパー群を実行してニュースを DB に保存する。

    NewsFetcherFactory を通してフェッチャーを生成するため、
    このクラスは infra 実装（RSSNewsFetcher / MaxunNewsFetcher）に直接依存しない。
    """

    def __init__(
        self,
        fetcher_factory: NewsFetcherFactory,
        config_repo: ScraperConfigRepository,
        raw_repo: RawNewsRepository,
        norm_repo: NormalizedNewsRepository,
        asset_repo: AssetRepository,
    ) -> None:
        self._factory = fetcher_factory
        self._config_repo = config_repo
        self._raw_repo = raw_repo
        self._norm_repo = norm_repo
        self._asset_repo = asset_repo

    async def run(
        self,
        source_name: str | None = None,
        symbols: list[str] | None = None,
        exchange_id: int | None = None,
    ) -> dict[str, tuple[int, int]]:
        """アクティブなスクレイパーを実行してニュースを保存する。

        Args:
            source_name: 指定した場合はそのソースのみ実行する。None なら全ソース。
            symbols: 絞り込む銘柄シンボル。None なら全記事。
            exchange_id: アセット解決に使う取引所 ID。

        Returns:
            source_name → (raw_saved, normalized_saved) のマップ。
        """
        if source_name:
            config = await self._config_repo.find_by_source_name(source_name)
            configs = [config] if config else []
        else:
            configs = await self._config_repo.find_all_active()

        results: dict[str, tuple[int, int]] = {}
        now = datetime.now(tz=UTC)

        for config in configs:
            fetcher = self._factory.create(config)
            fetch_uc = FetchNewsUseCase(
                fetcher=fetcher,
                raw_repo=self._raw_repo,
                norm_repo=self._norm_repo,
                asset_repo=self._asset_repo,
            )
            raw_saved, normalized_saved = await fetch_uc.run(symbols=symbols, exchange_id=exchange_id)
            await self._config_repo.update_last_run_at(config.id, now)
            results[config.source_name] = (raw_saved, normalized_saved)

        return results
