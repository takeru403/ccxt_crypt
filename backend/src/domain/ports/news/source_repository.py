from datetime import datetime
from typing import Protocol

from src.domain.entity.news import NewsSourceEntity, ScraperConfigEntity
from src.domain.enums.news import FetchMethod, SourceCategory


class NewsSourceRepository(Protocol):
    """news_sources の永続化・検索を担う Port。"""

    async def find_all(self) -> list[NewsSourceEntity]:
        """全ニュースソースを返す。"""
        ...

    async def find_by_name(self, name: str) -> NewsSourceEntity | None:
        """名前でソースを検索する。"""
        ...

    async def save(
        self,
        name: str,
        base_url: str,
        category: SourceCategory,
        credibility: float,
    ) -> NewsSourceEntity:
        """新規ニュースソースを保存して返す。"""
        ...

    async def update_avg_latency(self, source_id: int, avg_latency_sec: int) -> None:
        """avg_impact_latency_sec を更新する。news_price_impact 集計後に呼び出す。"""
        ...


class ScraperConfigRepository(Protocol):
    """scraper_configs の永続化・検索を担う Port。"""

    async def find_all_active(self) -> list[ScraperConfigEntity]:
        """is_active=True の全設定を返す。sync-news が対象ソースを列挙するために使う。"""
        ...

    async def find_by_source_name(self, source_name: str) -> ScraperConfigEntity | None:
        """ソース名で設定を検索する。"""
        ...

    async def save(
        self,
        source_id: int,
        source_name: str,
        target_url: str,
        schedule: dict,
        field_mapping: dict,
        fetch_method: FetchMethod = FetchMethod.MAXUN,
    ) -> ScraperConfigEntity:
        """新規スクレイパー設定を保存して返す。robot_id は後から update_robot_id で設定する。"""
        ...

    async def update_robot_id(self, config_id: int, robot_id: str) -> None:
        """Maxunへのロボット登録後に robot_id を更新する。"""
        ...

    async def update_last_run_at(self, config_id: int, ran_at: datetime) -> None:
        """sync-news 実行後に last_run_at を更新する。"""
        ...
