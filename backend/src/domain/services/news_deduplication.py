"""ニュース重複排除ドメインサービス。

「同一記事の定義」というドメイン知識をここに集約する。

Layer1 (raw_news) : source_name + external_id の組み合わせで同一と判断
Layer2 (normalized_news): content_hash = SHA-256(title|canonical_url) で同一と判断

重複チェックの判定基準はドメイン知識であるため、
Repository の実装詳細（SQL）ではなく、このサービスが提供する。
"""

from __future__ import annotations

from src.domain.entity.news import RawNewsItem
from src.domain.news_hash import canonical_url, content_hash
from src.domain.ports.news import NormalizedNewsRepository, RawNewsRepository


class NewsDeduplicationService:
    """ニュースの重複判定を担うドメインサービス。

    UseCase がこのサービスを通して重複チェックを行うことで、
    「どのキーで重複とみなすか」という判断をドメイン層に留める。
    """

    def __init__(
        self,
        raw_repo: RawNewsRepository,
        norm_repo: NormalizedNewsRepository,
    ) -> None:
        self._raw_repo = raw_repo
        self._norm_repo = norm_repo

    async def is_raw_duplicate(self, item: RawNewsItem) -> bool:
        """Layer1 の重複チェック。

        external_id が存在する場合は source_name + external_id で判定する。
        external_id が None の場合は重複なし扱い（Layer2 で content_hash が判定する）。
        """
        if item.external_id is None:
            return False
        return await self._raw_repo.exists(item.source_name, item.external_id)

    async def is_normalized_duplicate(self, item: RawNewsItem) -> bool:
        """Layer2 の重複チェック。

        content_hash = SHA-256(title|canonical_url) で判定する。
        同一イベントを複数ソースが報道している場合も重複とみなす。
        """
        c_url = canonical_url(str(item.url.value))
        c_hash = content_hash(item.title, c_url)
        return await self._norm_repo.exists_by_hash(c_hash)

    @staticmethod
    def compute_content_hash(item: RawNewsItem) -> str:
        """item の content_hash を返す（保存時の参照用）。"""
        c_url = canonical_url(str(item.url.value))
        return content_hash(item.title, c_url)
