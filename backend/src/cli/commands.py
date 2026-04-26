"""CLI コマンド定義。

使用例:
    uv run python main.py sync-ohlcv --asset-id 1 --symbol BTC/USDT --timeframe 1h
    uv run python main.py sync-balance --account-id 1
    uv run python main.py sync-positions --account-id 2 --exchange-id 1
    uv run python main.py show-balance --account-id 1
    uv run python main.py show-ohlcv --asset-id 1 --timeframe 1h --limit 10
"""

import argparse
import asyncio
from datetime import UTC

from src.config.app_config import app_config
from src.infra.crypt.ccxt_client import CcxtClient
from src.infra.database import AsyncSessionFactory
from src.infra.database.news import (
    NewsAnalysisRepositoryImpl,
    NormalizedNewsRepositoryImpl,
)
from src.infra.database.trading import (
    AssetRepositoryImpl,
    BalanceRepositoryImpl,
    OHLCVRepositoryImpl,
    PositionRepositoryImpl,
)
from src.usecase import (
    SyncBalanceUseCase,
    SyncOHLCVUseCase,
    SyncPositionsUseCase,
)

# ------------------------------------------------------------------
# sync-ohlcv
# ------------------------------------------------------------------


async def _sync_ohlcv(asset_id: int, symbol: str, timeframe: str, limit: int) -> None:
    async with AsyncSessionFactory() as session, CcxtClient(app_config.exchange) as client:
        uc = SyncOHLCVUseCase(
            ccxt_client=client,
            ohlcv_repo=OHLCVRepositoryImpl(session),
        )
        count = await uc.run(asset_id=asset_id, symbol=symbol, timeframe=timeframe, limit=limit)
        await session.commit()
    print(f"Saved {count} candles (asset_id={asset_id}, symbol={symbol}, timeframe={timeframe})")


def cmd_sync_ohlcv(args: argparse.Namespace) -> None:
    asyncio.run(_sync_ohlcv(args.asset_id, args.symbol, args.timeframe, args.limit))


# ------------------------------------------------------------------
# sync-balance
# ------------------------------------------------------------------


async def _sync_balance(account_id: int) -> None:
    async with AsyncSessionFactory() as session, CcxtClient(app_config.exchange) as client:
        uc = SyncBalanceUseCase(
            ccxt_client=client,
            balance_repo=BalanceRepositoryImpl(session),
        )
        saved = await uc.run(account_id=account_id)
        await session.commit()
    print(f"Saved {len(saved)} balance entries (account_id={account_id})")
    for b in saved:
        print(f"  {b.currency}: total={b.total}  free={b.free}  used={b.used}")


def cmd_sync_balance(args: argparse.Namespace) -> None:
    asyncio.run(_sync_balance(args.account_id))


# ------------------------------------------------------------------
# sync-positions
# ------------------------------------------------------------------


async def _sync_positions(account_id: int, exchange_id: int) -> None:
    async with AsyncSessionFactory() as session, CcxtClient(app_config.exchange) as client:
        uc = SyncPositionsUseCase(
            ccxt_client=client,
            position_repo=PositionRepositoryImpl(session),
            asset_repo=AssetRepositoryImpl(session),
        )
        saved = await uc.run(account_id=account_id, exchange_id=exchange_id)
        await session.commit()
    print(f"Synced {len(saved)} positions (account_id={account_id})")
    for p in saved:
        print(f"  asset_id={p.asset_id}  side={p.side}  amount={p.amount}  entry={p.avg_entry_price}")


def cmd_sync_positions(args: argparse.Namespace) -> None:
    asyncio.run(_sync_positions(args.account_id, args.exchange_id))


# ------------------------------------------------------------------
# show-balance
# ------------------------------------------------------------------


async def _show_balance(account_id: int) -> None:
    async with AsyncSessionFactory() as session:
        repo = BalanceRepositoryImpl(session)
        balances = await repo.find_latest(account_id=account_id)
    if not balances:
        print(f"No balance records found (account_id={account_id})")
        return
    print(f"Latest balance (account_id={account_id}):")
    for b in balances:
        print(f"  {b.currency}: total={b.total}  free={b.free}  used={b.used}")


def cmd_show_balance(args: argparse.Namespace) -> None:
    asyncio.run(_show_balance(args.account_id))


# ------------------------------------------------------------------
# show-ohlcv
# ------------------------------------------------------------------


async def _show_ohlcv(asset_id: int, timeframe: str, limit: int) -> None:
    from datetime import datetime, timedelta

    from src.infra.database.trading import OHLCVRepositoryImpl

    async with AsyncSessionFactory() as session:
        repo = OHLCVRepositoryImpl(session)
        since = datetime.now(tz=UTC) - timedelta(days=365)
        candles = await repo.find(asset_id=asset_id, timeframe=timeframe, since=since)
    candles = candles[-limit:]
    if not candles:
        print(f"No OHLCV records found (asset_id={asset_id}, timeframe={timeframe})")
        return
    print(f"OHLCV (asset_id={asset_id}, timeframe={timeframe}, last {len(candles)} bars):")
    for c in candles:
        print(f"  {c.ts}  O={c.open.value}  H={c.high.value}  L={c.low.value}  C={c.close.value}  V={c.volume.value}")


def cmd_show_ohlcv(args: argparse.Namespace) -> None:
    asyncio.run(_show_ohlcv(args.asset_id, args.timeframe, args.limit))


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
        print(f"No news found (asset_id={asset_id})")
        return
    print(f"Recent news (asset_id={asset_id}, last {len(items)}):")
    for n in items:
        print(f"  [{n.ingested_at:%Y-%m-%d %H:%M}] {n.title[:80]}")
        print(f"    {n.canonical_url}")


def cmd_show_news(args: argparse.Namespace) -> None:
    asyncio.run(_show_news(args.asset_id, args.limit))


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
        print(f"No analysis found (asset_id={asset_id})")
        return
    print(f"News analysis (asset_id={asset_id}, last {len(items)}):")
    for a in items:
        print(
            f"  [{a.analyzed_at:%Y-%m-%d %H:%M}]"
            f"  {a.direction.value:<8}"
            f"  conf={float(a.confidence.value):.2f}"
            f"  novelty={a.novelty.value}"
            f"  event={a.event_type.value}"
        )
        print(f"    {a.reasoning[:100]}")


def cmd_show_analysis(args: argparse.Namespace) -> None:
    asyncio.run(_show_analysis(args.asset_id, args.limit))


# ------------------------------------------------------------------
# パーサ構築
# ------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="ccxt_crypt CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # sync-ohlcv
    p = sub.add_parser("sync-ohlcv", help="取引所から OHLCV を同期して DB に保存する")
    p.add_argument("--asset-id", type=int, required=True, help="DB アセット ID")
    p.add_argument("--symbol", required=True, help="取引所シンボル (例: BTC/USDT)")
    p.add_argument("--timeframe", default="1h", help="時間軸 (デフォルト: 1h)")
    p.add_argument("--limit", type=int, default=500, help="最大取得本数 (デフォルト: 500)")
    p.set_defaults(func=cmd_sync_ohlcv)

    # sync-balance
    p = sub.add_parser("sync-balance", help="取引所から残高を取得して DB に保存する")
    p.add_argument("--account-id", type=int, required=True, help="DB 口座 ID")
    p.set_defaults(func=cmd_sync_balance)

    # sync-positions
    p = sub.add_parser("sync-positions", help="取引所からポジションを取得して DB に反映する")
    p.add_argument("--account-id", type=int, required=True, help="DB 口座 ID")
    p.add_argument("--exchange-id", type=int, required=True, help="DB 取引所 ID")
    p.set_defaults(func=cmd_sync_positions)

    # show-balance
    p = sub.add_parser("show-balance", help="DB から最新残高を表示する")
    p.add_argument("--account-id", type=int, required=True, help="DB 口座 ID")
    p.set_defaults(func=cmd_show_balance)

    # show-ohlcv
    p = sub.add_parser("show-ohlcv", help="DB から OHLCV を表示する")
    p.add_argument("--asset-id", type=int, required=True, help="DB アセット ID")
    p.add_argument("--timeframe", default="1h", help="時間軸 (デフォルト: 1h)")
    p.add_argument("--limit", type=int, default=10, help="表示件数 (デフォルト: 10)")
    p.set_defaults(func=cmd_show_ohlcv)

    # show-news
    p = sub.add_parser("show-news", help="DB から直近ニュースを表示する")
    p.add_argument("--asset-id", type=int, required=True, help="DB アセット ID")
    p.add_argument("--limit", type=int, default=10, help="表示件数 (デフォルト: 10)")
    p.set_defaults(func=cmd_show_news)

    # show-analysis
    p = sub.add_parser("show-analysis", help="DB からニュース分析結果を表示する")
    p.add_argument("--asset-id", type=int, required=True, help="DB アセット ID")
    p.add_argument("--limit", type=int, default=10, help="表示件数 (デフォルト: 10)")
    p.set_defaults(func=cmd_show_analysis)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)
