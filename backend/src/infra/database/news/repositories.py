from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entity.news import (
    NewsAnalysisEntity,
    NormalizedNewsEntity,
    RawNewsEntity,
    RawNewsItem,
    TradingSignal,
)
from src.domain.enums.llm_model import LLMModel
from src.domain.news_hash import canonical_url as _canonical_url
from src.domain.news_hash import content_hash as _content_hash

from .analysis import NewsAnalysis
from .normalized_news import NormalizedNews, normalized_news_assets
from .raw_news import RawNews


class RawNewsRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, item: RawNewsItem) -> RawNewsEntity:
        obj = RawNews(
            source_name=item.source_name,
            fetch_method=item.fetch_method,
            external_id=item.external_id,
            raw_payload=item.raw_payload,
        )
        self._session.add(obj)
        await self._session.flush()
        return RawNewsEntity.from_orm(obj)

    async def exists(self, source_name: str, external_id: str) -> bool:
        stmt = select(
            exists().where(
                RawNews.source_name == source_name,
                RawNews.external_id == external_id,
            )
        )
        result = await self._session.execute(stmt)
        return bool(result.scalar_one())


class NormalizedNewsRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def exists_by_hash(self, content_hash: str) -> bool:
        stmt = select(exists().where(NormalizedNews.content_hash == content_hash))
        result = await self._session.execute(stmt)
        return bool(result.scalar_one())

    async def save(
        self,
        item: RawNewsItem,
        raw_id: int,
        asset_ids: list[int],
        first_seen_at: datetime,
    ) -> NormalizedNewsEntity:
        url_str = str(item.url.value)
        canonical = _canonical_url(url_str)
        c_hash = _content_hash(item.title, canonical)
        now = datetime.now(tz=UTC)

        obj = NormalizedNews(
            raw_id=raw_id,
            source_name=item.source_name,
            fetch_method=item.fetch_method,
            source_published_at=item.source_published_at,
            ingested_at=now,
            first_seen_at=first_seen_at,
            title=item.title,
            summary=item.summary,
            canonical_url=canonical,
            content_hash=c_hash,
            language=item.language,
            content_type=item.content_type,
            market_scope=item.market_scope,
            importance_hint=item.importance_hint,
            raw_sentiment=item.raw_sentiment,
            source_domain=urlparse(canonical).netloc or None,
            event_key=None,
        )
        self._session.add(obj)
        await self._session.flush()

        if asset_ids:
            await self._session.execute(
                normalized_news_assets.insert(),
                [{"news_id": obj.id, "asset_id": aid} for aid in asset_ids],
            )

        return NormalizedNewsEntity.from_orm(obj)

    async def find_unanalyzed(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NormalizedNewsEntity]:
        stmt = (
            select(NormalizedNews)
            .join(
                normalized_news_assets,
                NormalizedNews.id == normalized_news_assets.c.news_id,
            )
            .outerjoin(NewsAnalysis, NormalizedNews.id == NewsAnalysis.news_id)
            .where(
                normalized_news_assets.c.asset_id == asset_id,
                NormalizedNews.ingested_at >= since,
                NewsAnalysis.id.is_(None),
            )
            .order_by(NormalizedNews.ingested_at.desc())
        )
        result = await self._session.execute(stmt)
        return [NormalizedNewsEntity.from_orm(row) for row in result.scalars().all()]

    async def find_recent(
        self,
        asset_id: int,
        since: datetime,
    ) -> list[NormalizedNewsEntity]:
        stmt = (
            select(NormalizedNews)
            .join(
                normalized_news_assets,
                NormalizedNews.id == normalized_news_assets.c.news_id,
            )
            .where(
                normalized_news_assets.c.asset_id == asset_id,
                NormalizedNews.ingested_at >= since,
            )
            .order_by(NormalizedNews.ingested_at.desc())
        )
        result = await self._session.execute(stmt)
        return [NormalizedNewsEntity.from_orm(row) for row in result.scalars().all()]


class NewsAnalysisRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self,
        news_id: int,
        signal: TradingSignal,
        llm_model: LLMModel,
        strategy_run_id: int | None = None,
    ) -> NewsAnalysisEntity:
        obj = NewsAnalysis(
            news_id=news_id,
            strategy_run_id=strategy_run_id,
            llm_model=str(llm_model),
            direction=signal.direction,
            confidence=signal.confidence,
            novelty=signal.novelty,
            market_scope=signal.market_scope,
            event_type=signal.event_type,
            reasoning=signal.reasoning,
        )
        self._session.add(obj)
        await self._session.flush()
        return NewsAnalysisEntity.from_orm(obj)

    async def find_latest_by_asset(
        self,
        asset_id: int,
        since: datetime,
        limit: int = 20,
    ) -> list[NewsAnalysisEntity]:
        stmt = (
            select(NewsAnalysis)
            .join(NormalizedNews, NewsAnalysis.news_id == NormalizedNews.id)
            .join(
                normalized_news_assets,
                NormalizedNews.id == normalized_news_assets.c.news_id,
            )
            .where(
                normalized_news_assets.c.asset_id == asset_id,
                NormalizedNews.ingested_at >= since,
            )
            .order_by(NewsAnalysis.analyzed_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [NewsAnalysisEntity.from_orm(row) for row in result.scalars().all()]
