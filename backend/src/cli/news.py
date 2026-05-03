"""ニュース・スクレイパー関連 CLI コマンド。

使用例:
    uv run python main.py news register-scraper --source coindesk --base-url https://coindesk.com --url https://coindesk.com/markets
    uv run python main.py news sync-news
    uv run python main.py news sync-news --source coindesk --symbols BTC ETH
    uv run python main.py news measure-impact --asset-id 1
    uv run python main.py news show-scrapers
    uv run python main.py news show-news --asset-id 1
    uv run python main.py news show-analysis --asset-id 1
"""

import asyncio
from datetime import UTC
from typing import Annotated

import typer

from src.config.app_config import app_config
from src.domain.enums.news import FetchMethod, SourceCategory
from src.infra.database import AsyncSessionFactory
from src.infra.database.news import (
    NewsAnalysisRepositoryImpl,
    NewsPriceImpactRepositoryImpl,
    NewsSourceRepositoryImpl,
    NormalizedNewsRepositoryImpl,
    RawNewsRepositoryImpl,
    ScraperConfigRepositoryImpl,
)
from src.infra.database.trading import AssetRepositoryImpl, OHLCVRepositoryImpl
from src.infra.maxun.client import MaxunClient
from src.infra.news.fetcher_factory import NewsFetcherFactoryImpl
from src.infra.slack import SlackNotifier
from src.usecase import (
    AnalyzeNewsUseCase,
    MeasurePriceImpactUseCase,
    RegisterScraperUseCase,
    SyncNewsUseCase,
)

news_app = typer.Typer(help="ニュース・スクレイパー関連コマンド")


# ------------------------------------------------------------------
# show-news
# ------------------------------------------------------------------


async def _show_news(asset_id: int, limit: int) -> None:
    from datetime import datetime, timedelta

    async with AsyncSessionFactory() as session:
        repo = NormalizedNewsRepositoryImpl(session)
        since = datetime.now(tz=UTC) - timedelta(days=7)
        items = await repo.find_recent(asset_id=asset_id, since=since)
    items = items[:limit]
    if not items:
        typer.echo(f"No news found (asset_id={asset_id})")
        return
    typer.echo(f"Recent news (asset_id={asset_id}, last {len(items)}):")
    for n in items:
        typer.echo(f"  [{n.ingested_at:%Y-%m-%d %H:%M}] {n.title[:80]}")
        typer.echo(f"    {n.canonical_url}")


@news_app.command("show-news")
def show_news(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    limit: Annotated[int, typer.Option(help="表示件数")] = 10,
) -> None:
    """DB から直近ニュースを表示する。"""
    asyncio.run(_show_news(asset_id, limit))


# ------------------------------------------------------------------
# show-analysis
# ------------------------------------------------------------------


async def _show_analysis(asset_id: int, limit: int) -> None:
    from datetime import datetime, timedelta

    async with AsyncSessionFactory() as session:
        repo = NewsAnalysisRepositoryImpl(session)
        since = datetime.now(tz=UTC) - timedelta(days=7)
        items = await repo.find_latest_by_asset(asset_id=asset_id, since=since, limit=limit)
    if not items:
        typer.echo(f"No analysis found (asset_id={asset_id})")
        return
    typer.echo(f"News analysis (asset_id={asset_id}, last {len(items)}):")
    for a in items:
        typer.echo(
            f"  [{a.analyzed_at:%Y-%m-%d %H:%M}]"
            f"  {a.direction.value:<8}"
            f"  conf={float(a.confidence.value):.2f}"
            f"  novelty={a.novelty.value}"
            f"  event={a.event_type.value}"
        )
        typer.echo(f"    {a.reasoning[:100]}")


@news_app.command("show-analysis")
def show_analysis(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    limit: Annotated[int, typer.Option(help="表示件数")] = 10,
) -> None:
    """DB からニュース分析結果を表示する。"""
    asyncio.run(_show_analysis(asset_id, limit))


# ------------------------------------------------------------------
# register-scraper
# ------------------------------------------------------------------


async def _register_scraper(
    source: str,
    base_url: str,
    target_url: str,
    fetch_method: str,
    category: str,
    credibility: float,
    field_mapping_str: str | None,
    schedule_str: str | None,
) -> None:
    import json

    field_mapping = json.loads(field_mapping_str) if field_mapping_str else None
    schedule = json.loads(schedule_str) if schedule_str else None
    source_category = SourceCategory(category)
    method = FetchMethod(fetch_method)

    async with AsyncSessionFactory() as session, MaxunClient(app_config.maxun) as client:
        uc = RegisterScraperUseCase(
            maxun_client=client,
            source_repo=NewsSourceRepositoryImpl(session),
            config_repo=ScraperConfigRepositoryImpl(session),
        )
        config_id, robot_id = await uc.run(
            source_name=source,
            base_url=base_url,
            target_url=target_url,
            fetch_method=method,
            category=source_category,
            credibility=credibility,
            field_mapping=field_mapping,
            schedule=schedule,
        )
        await session.commit()
    suffix = f"  robot_id={robot_id}" if robot_id else ""
    typer.echo(f"Registered scraper: source={source}  config_id={config_id}  fetch_method={fetch_method}{suffix}")


@news_app.command("register-scraper")
def register_scraper(
    source: Annotated[str, typer.Option(help="ソース識別名 (例: CoinDesk)")],
    base_url: Annotated[str, typer.Option("--base-url", help="ソースのベース URL (例: https://coindesk.com)")],
    url: Annotated[str, typer.Option(help="スクレイプ対象 URL。RSS の場合はフィード URL")],
    fetch_method: Annotated[str, typer.Option("--fetch-method", help="取得手段: rss / maxun")] = "rss",
    category: Annotated[str, typer.Option(help="ソースカテゴリ")] = "crypto_native",
    credibility: Annotated[float, typer.Option(help="信頼性スコア 0.0〜1.0")] = 0.5,
    field_mapping: Annotated[
        str | None, typer.Option("--field-mapping", help="フィールドマッピング JSON文字列")
    ] = None,
    schedule: Annotated[
        str | None, typer.Option(help="Maxun スケジュール JSON文字列 (fetch_method=maxun 時のみ有効)")
    ] = None,
) -> None:
    """スクレイパー設定を DB に保存する。RSS と Maxun の両方に対応。

    RSS 登録例:
        news register-scraper --source CoinDesk --base-url https://coindesk.com \\
            --url https://www.coindesk.com/arc/outboundfeeds/rss --fetch-method rss

    Maxun 登録例:
        news register-scraper --source CoinDesk --base-url https://coindesk.com \\
            --url https://coindesk.com/markets --fetch-method maxun
    """
    asyncio.run(_register_scraper(source, base_url, url, fetch_method, category, credibility, field_mapping, schedule))


# ------------------------------------------------------------------
# sync-news
# ------------------------------------------------------------------


async def _sync_news(
    source: str | None,
    symbols: list[str] | None,
    exchange_id: int | None,
) -> None:
    async with AsyncSessionFactory() as session, MaxunClient(app_config.maxun) as client:
        uc = SyncNewsUseCase(
            fetcher_factory=NewsFetcherFactoryImpl(client),
            config_repo=ScraperConfigRepositoryImpl(session),
            raw_repo=RawNewsRepositoryImpl(session),
            norm_repo=NormalizedNewsRepositoryImpl(session),
            asset_repo=AssetRepositoryImpl(session),
        )
        results = await uc.run(
            source_name=source,
            symbols=symbols if symbols else None,
            exchange_id=exchange_id,
        )
        await session.commit()

    total_raw = sum(r for r, _ in results.values())
    total_norm = sum(n for _, n in results.values())
    typer.echo(f"sync-news complete: {len(results)} source(s)  raw_saved={total_raw}  normalized_saved={total_norm}")
    for src, (raw_saved, norm_saved) in results.items():
        typer.echo(f"  {src:<30}  raw={raw_saved}  normalized={norm_saved}")


@news_app.command("sync-news")
def sync_news(
    source: Annotated[str | None, typer.Option(help="特定ソースのみ実行 (省略時は全ソース)")] = None,
    symbols: Annotated[
        list[str] | None, typer.Option(help="絞り込む銘柄シンボル (例: --symbols BTC --symbols ETH)")
    ] = None,
    exchange_id: Annotated[int | None, typer.Option("--exchange-id", help="アセット解決に使う取引所 ID")] = None,
) -> None:
    """Maxun スクレイパーを実行してニュースを DB に保存する。"""
    asyncio.run(_sync_news(source, symbols, exchange_id))


# ------------------------------------------------------------------
# measure-impact
# ------------------------------------------------------------------


async def _measure_impact(asset_id: int, timeframe: str, limit: int) -> None:
    async with AsyncSessionFactory() as session:
        uc = MeasurePriceImpactUseCase(
            impact_repo=NewsPriceImpactRepositoryImpl(session),
            analysis_repo=NewsAnalysisRepositoryImpl(session),
            ohlcv_repo=OHLCVRepositoryImpl(session),
        )
        updated = await uc.run(asset_id=asset_id, timeframe=timeframe, limit=limit)
        await session.commit()
    typer.echo(f"measure-impact: updated {updated} records (asset_id={asset_id}, timeframe={timeframe})")


@news_app.command("measure-impact")
def measure_impact(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    timeframe: Annotated[str, typer.Option(help="OHLCV 時間軸")] = "1h",
    limit: Annotated[int, typer.Option(help="一度に処理するレコード数")] = 100,
) -> None:
    """ニュース後の価格変動を測定して LLM 予測精度を検証する。"""
    asyncio.run(_measure_impact(asset_id, timeframe, limit))


# ------------------------------------------------------------------
# analyze-news
# ------------------------------------------------------------------


async def _analyze_news(asset_id: int, since_hours: int, limit: int) -> None:
    from src.domain.enums.llm_model import ClaudeModel
    from src.domain.llm.news_analyst.analyzer import NewsAnalyst
    from src.infra.llm.openai_client import OpenAILLMClient

    llm_client = OpenAILLMClient(app_config.openai)
    analyst = NewsAnalyst(llm_client=llm_client, model=ClaudeModel.SONNET_4_6)

    async with AsyncSessionFactory() as session:
        uc = AnalyzeNewsUseCase(
            analyst=analyst,
            norm_repo=NormalizedNewsRepositoryImpl(session),
            analysis_repo=NewsAnalysisRepositoryImpl(session),
            notifier=SlackNotifier(app_config.slack),
        )
        results = await uc.run(asset_id=asset_id, since_hours=since_hours, limit=limit)
        await session.commit()

    typer.echo(f"analyze-news: {len(results)} article(s) analyzed (asset_id={asset_id})")
    for a in results:
        typer.echo(
            f"  direction={a.direction.value:<8}  conf={float(a.confidence.value):.2f}  event={a.event_type.value}"
        )


@news_app.command("analyze-news")
def analyze_news(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    since_hours: Annotated[int, typer.Option("--since-hours", help="何時間前からの記事を対象にするか")] = 24,
    limit: Annotated[int, typer.Option(help="最大処理件数（LLM コスト制御）")] = 20,
) -> None:
    """未分析ニュースを LLM で分析し、高信頼度シグナルを Slack に通知する。

    例:
        uv run ccxt-crypt news analyze-news --asset-id 1 --since-hours 24 --limit 10
    """
    asyncio.run(_analyze_news(asset_id, since_hours, limit))


# ------------------------------------------------------------------
# show-scrapers
# ------------------------------------------------------------------


async def _show_scrapers() -> None:
    async with AsyncSessionFactory() as session:
        source_repo = NewsSourceRepositoryImpl(session)
        config_repo = ScraperConfigRepositoryImpl(session)
        sources = await source_repo.find_all()
        configs = await config_repo.find_all_active()

    typer.echo(f"News sources ({len(sources)}):")
    for s in sources:
        typer.echo(
            f"  [{s.id}] {s.name:<30}  category={s.category.value:<15}"
            f"  credibility={s.credibility:.2f}"
            f"  avg_latency={s.avg_impact_latency_sec or 'N/A'}s"
        )

    typer.echo(f"\nActive scraper configs ({len(configs)}):")
    for c in configs:
        last_run = c.last_run_at.strftime("%Y-%m-%d %H:%M") if c.last_run_at else "never"
        robot_info = f"  robot_id={c.robot_id:<36}" if c.robot_id else ""
        typer.echo(f"  [{c.id}] {c.source_name:<30}  method={c.fetch_method.value:<8}{robot_info}  last_run={last_run}")
        typer.echo(f"       url={c.target_url}")


@news_app.command("show-scrapers")
def show_scrapers() -> None:
    """登録済みスクレイパーとニュースソースを表示する。"""
    asyncio.run(_show_scrapers())
