"""ニュース取得 UseCase。

NewsFetcher でニュースを取得し、RawNews → NormalizedNews の順に保存する。
重複は external_id（Layer1）と content_hash（Layer2）でそれぞれ排除する。
"""

from datetime import UTC, datetime

from src.domain.news_hash import canonical_url, content_hash
from src.domain.ports.news import NewsFetcher, NormalizedNewsRepository, RawNewsRepository
from src.domain.ports.trading import AssetRepository


class FetchNewsUseCase:
    """NewsFetcher からニュースを取得して 2 層に保存する。

    Layer1 (raw_news):
        external_id が重複する場合はスキップ。
        external_id が None の記事は常に保存し Layer2 でハッシュ重複チェックする。

    Layer2 (normalized_news):
        content_hash = SHA-256(title|canonical_url) が重複する場合はスキップ。
    """

    def __init__(
        self,
        fetcher: NewsFetcher,
        raw_repo: RawNewsRepository,
        norm_repo: NormalizedNewsRepository,
        asset_repo: AssetRepository,
    ) -> None:
        self._fetcher = fetcher
        self._raw_repo = raw_repo
        self._norm_repo = norm_repo
        self._asset_repo = asset_repo

    async def run(
        self,
        symbols: list[str] | None = None,
        exchange_id: int | None = None,
    ) -> tuple[int, int]:
        """ニュースを取得・保存する。

        Args:
            symbols: 絞り込む銘柄シンボルのリスト。None なら全記事。
            exchange_id: アセット解決に使う取引所 ID。None なら asset_ids は空になる。

        Returns:
            (raw_saved, normalized_saved) の件数タプル。
        """
        items = await self._fetcher.fetch(symbols)
        now = datetime.now(tz=UTC)
        raw_saved = 0
        normalized_saved = 0

        for item in items:
            # --- Layer1: 重複チェック ---
            if item.external_id and await self._raw_repo.exists(item.source_name, item.external_id):
                continue

            raw_entity = await self._raw_repo.save(item)
            raw_saved += 1

            # --- Layer2: ハッシュ重複チェック ---
            c_url = canonical_url(str(item.url.value))
            c_hash = content_hash(item.title, c_url)
            if await self._norm_repo.exists_by_hash(c_hash):
                continue

            # 関連アセット解決
            asset_ids: list[int] = []
            if exchange_id and item.symbols:
                for sym in item.symbols:
                    asset = await self._asset_repo.find_by_symbol(exchange_id, sym)
                    if asset is not None:
                        asset_ids.append(asset.id)

            await self._norm_repo.save(item, raw_entity.id, asset_ids, now)
            normalized_saved += 1

        return raw_saved, normalized_saved
