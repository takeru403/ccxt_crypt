"""RegisterScraperUseCase: スクレイパー設定を DB に保存する。

初回セットアップ時に一度だけ実行する。
fetch_method=maxun の場合は Maxun にロボットを作成して robot_id を保存する。
fetch_method=rss   の場合は Maxun を使わず target_url（RSS URL）のみ保存する。

既存のソース名があれば scraper_config のみ追加、なければ news_sources も新規作成する。
"""

from src.domain.enums.news import FetchMethod, SourceCategory
from src.domain.ports.news import NewsSourceRepository, ScraperConfigRepository
from src.infra.maxun.client import MaxunClient


class RegisterScraperUseCase:
    """スクレイパー設定を scraper_configs / news_sources に保存する。

    fetch_method=maxun フロー:
        1. news_sources にソースがなければ作成する
        2. Maxun REST API でロボットを作成する
        3. scraper_configs にロボット設定を保存する
        4. robot_id を scraper_configs に書き戻す

    fetch_method=rss フロー:
        1. news_sources にソースがなければ作成する
        2. scraper_configs に RSS URL を保存する（Maxun は使わない）
    """

    def __init__(
        self,
        maxun_client: MaxunClient,
        source_repo: NewsSourceRepository,
        config_repo: ScraperConfigRepository,
    ) -> None:
        self._client = maxun_client
        self._source_repo = source_repo
        self._config_repo = config_repo

    async def run(
        self,
        source_name: str,
        base_url: str,
        target_url: str,
        fetch_method: FetchMethod = FetchMethod.MAXUN,
        category: SourceCategory = SourceCategory.CRYPTO_NATIVE,
        credibility: float = 0.5,
        field_mapping: dict | None = None,
        schedule: dict | None = None,
    ) -> tuple[int, str]:
        """スクレイパーを登録する。

        Args:
            source_name: ソース識別名。例: 'CoinDesk'。
            base_url: ソースのベースURL。例: 'https://coindesk.com'。
            target_url: スクレイプ対象URL。RSS の場合はフィード URL。
                例: 'https://www.coindesk.com/arc/outboundfeeds/rss'。
            fetch_method: 取得手段。'rss' または 'maxun'。
            category: ソースカテゴリ。
            credibility: 信頼性スコア（0.0〜1.0）。
            field_mapping: 出力フィールド → RawNewsItemのマッピング。
                RSS 例: {"title": "title", "url": "link", "summary": "summary"}
            schedule: Maxunスケジュール設定（fetch_method=maxun の時のみ有効）。

        Returns:
            (scraper_config_id, robot_id) のタプル。RSS の場合 robot_id は空文字。
        """
        # 1. news_sources の作成 or 取得
        source = await self._source_repo.find_by_name(source_name)
        if source is None:
            source = await self._source_repo.save(
                name=source_name,
                base_url=base_url,
                category=category,
                credibility=credibility,
            )

        robot_id = ""

        if fetch_method == FetchMethod.MAXUN:
            # 2. Maxun にロボットを登録
            robot = await self._client.create_robot(
                name=source_name,
                target_url=target_url,
                field_mapping=field_mapping,
            )
            # Maxun のレスポンス構造:
            # { "data": { "id": "<sequelize_pk>", "recording_meta": { "id": "<meta_uuid>", ... } } }
            # execute エンドポイント内部は recording_meta.id で Robot を検索するため、
            # scraper_configs に保存する robot_id は recording_meta.id を使う。
            robot_id = robot.get("recording_meta", {}).get("id", "")

        # 3. scraper_configs に保存
        config = await self._config_repo.save(
            source_id=source.id,
            source_name=source_name,
            target_url=target_url,
            schedule=schedule or {},
            field_mapping=field_mapping or {},
            fetch_method=fetch_method,
        )

        # 4. Maxun の場合は robot_id を書き戻す
        if robot_id:
            await self._config_repo.update_robot_id(config.id, robot_id)

        return config.id, robot_id
