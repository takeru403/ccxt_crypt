from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlparse

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entity.news import (
    NewsAnalysisEntity,
    NewsPriceImpactEntity,
    NewsSourceEntity,
    NormalizedNewsEntity,
    RawNewsEntity,
    RawNewsItem,
    ScraperConfigEntity,
    TradingSignal,
)
from src.domain.enums.llm_model import LLMModel
from src.domain.enums.news import FetchMethod, ImpactDirection, SourceCategory
from src.domain.news_hash import canonical_url as _canonical_url
from src.domain.news_hash import content_hash as _content_hash

from .analysis import NewsAnalysis
from .normalized_news import NormalizedNews, normalized_news_assets
from .price_impact import NewsPriceImpact
from .raw_news import RawNews
from .source import NewsSource, ScraperConfig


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


class NewsSourceRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_all(self) -> list[NewsSourceEntity]:
        stmt = select(NewsSource).order_by(NewsSource.name)
        result = await self._session.execute(stmt)
        return [NewsSourceEntity.from_orm(row) for row in result.scalars().all()]

    async def find_by_name(self, name: str) -> NewsSourceEntity | None:
        stmt = select(NewsSource).where(NewsSource.name == name)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return NewsSourceEntity.from_orm(obj) if obj else None

    async def save(
        self,
        name: str,
        base_url: str,
        category: SourceCategory,
        credibility: float,
    ) -> NewsSourceEntity:
        obj = NewsSource(name=name, base_url=base_url, category=category, credibility=credibility)
        self._session.add(obj)
        await self._session.flush()
        return NewsSourceEntity.from_orm(obj)

    async def update_avg_latency(self, source_id: int, avg_latency_sec: int) -> None:
        stmt = (
            update(NewsSource)
            .where(NewsSource.id == source_id)
            .values(avg_impact_latency_sec=avg_latency_sec)
        )
        await self._session.execute(stmt)


class ScraperConfigRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_all_active(self) -> list[ScraperConfigEntity]:
        stmt = select(ScraperConfig).where(ScraperConfig.is_active.is_(True)).order_by(ScraperConfig.id)
        result = await self._session.execute(stmt)
        return [ScraperConfigEntity.from_orm(row) for row in result.scalars().all()]

    async def find_by_source_name(self, source_name: str) -> ScraperConfigEntity | None:
        stmt = select(ScraperConfig).where(ScraperConfig.source_name == source_name)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return ScraperConfigEntity.from_orm(obj) if obj else None

    async def save(
        self,
        source_id: int,
        source_name: str,
        target_url: str,
        schedule: dict,
        field_mapping: dict,
        fetch_method: FetchMethod = FetchMethod.MAXUN,
    ) -> ScraperConfigEntity:
        obj = ScraperConfig(
            source_id=source_id,
            source_name=source_name,
            fetch_method=str(fetch_method),
            target_url=target_url,
            schedule=schedule,
            field_mapping=field_mapping,
        )
        self._session.add(obj)
        await self._session.flush()
        return ScraperConfigEntity.from_orm(obj)

    async def update_robot_id(self, config_id: int, robot_id: str) -> None:
        stmt = update(ScraperConfig).where(ScraperConfig.id == config_id).values(robot_id=robot_id)
        await self._session.execute(stmt)

    async def update_last_run_at(self, config_id: int, ran_at: datetime) -> None:
        stmt = update(ScraperConfig).where(ScraperConfig.id == config_id).values(last_run_at=ran_at)
        await self._session.execute(stmt)


class NewsPriceImpactRepositoryImpl:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self,
        news_analysis_id: int,
        asset_id: int,
        price_at_news: Decimal,
    ) -> NewsPriceImpactEntity:
        obj = NewsPriceImpact(
            news_analysis_id=news_analysis_id,
            asset_id=asset_id,
            price_at_news=price_at_news,
        )
        self._session.add(obj)
        await self._session.flush()
        return NewsPriceImpactEntity.from_orm(obj)

    async def update_prices(
        self,
        impact_id: int,
        price_1h_after: Decimal | None,
        price_4h_after: Decimal | None,
        price_24h_after: Decimal | None,
        actual_direction: ImpactDirection | None,
        prediction_correct: bool | None,
    ) -> NewsPriceImpactEntity:
        stmt = (
            update(NewsPriceImpact)
            .where(NewsPriceImpact.id == impact_id)
            .values(
                price_1h_after=price_1h_after,
                price_4h_after=price_4h_after,
                price_24h_after=price_24h_after,
                actual_direction=actual_direction,
                prediction_correct=prediction_correct,
            )
            .returning(NewsPriceImpact)
        )
        result = await self._session.execute(stmt)
        obj = result.scalar_one()
        return NewsPriceImpactEntity.from_orm(obj)

    async def find_pending(self, asset_id: int, limit: int = 100) -> list[NewsPriceImpactEntity]:
        stmt = (
            select(NewsPriceImpact)
            .where(
                NewsPriceImpact.asset_id == asset_id,
                NewsPriceImpact.price_24h_after.is_(None),
            )
            .order_by(NewsPriceImpact.measured_at.asc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [NewsPriceImpactEntity.from_orm(row) for row in result.scalars().all()]

    async def find_by_analysis_id(self, news_analysis_id: int) -> NewsPriceImpactEntity | None:
        stmt = select(NewsPriceImpact).where(NewsPriceImpact.news_analysis_id == news_analysis_id)
        result = await self._session.execute(stmt)
        obj = result.scalar_one_or_none()
        return NewsPriceImpactEntity.from_orm(obj) if obj else None
