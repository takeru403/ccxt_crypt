"""取引・残高・OHLCV 関連 CLI コマンド。

使用例:
    uv run ccxt-crypt trading sync-ohlcv --asset-id 1 --symbol BTC/USDT --timeframe 1h
    uv run ccxt-crypt trading sync-balance --account-id 1
    uv run ccxt-crypt trading sync-positions --account-id 2 --exchange-id 1
    uv run ccxt-crypt trading show-balance --account-id 1
    uv run ccxt-crypt trading show-ohlcv --asset-id 1 --timeframe 1h --limit 10
    uv run ccxt-crypt trading place-order --account-id 1 --asset-id 1 --symbol BTC/USDT --side buy --type market --amount 0.001
    uv run ccxt-crypt trading poll-order --exchange-order-id 12345 --symbol BTC/USDT
    uv run ccxt-crypt trading cancel-order --exchange-order-id 12345 --symbol BTC/USDT
    uv run ccxt-crypt trading show-orders --account-id 1
    uv run ccxt-crypt trading optimize --asset-id 1 --strategy lppls --timeframe 1d --optimizer grid --param "window_days=100,200,252" --param "short_threshold=0.6,0.7,0.8"
"""

import asyncio
from datetime import UTC, datetime
from typing import Annotated

import typer

from src.config.app_config import app_config
from src.domain.enums.trading import AssetType, MarketType
from src.infra.crypt.gmo_client import GmoCoinClient
from src.infra.database import AsyncSessionFactory
from src.infra.database.trading import (
    AssetRepositoryImpl,
    BalanceRepositoryImpl,
    ExchangeRepositoryImpl,
    OHLCVRepositoryImpl,
    PositionRepositoryImpl,
)
from src.infra.slack import SlackNotifier
from src.usecase import (
    CancelOrderInput,
    CancelOrderUseCase,
    LiveTradeConfig,
    ObjectiveMetric,
    OptimizeInput,
    OptimizeStrategyUseCase,
    PlaceOrderInput,
    PlaceOrderUseCase,
    PollOrderInput,
    PollOrderUseCase,
    RiskConfig,
    RunBacktestInput,
    RunBacktestUseCase,
    RunLiveUseCase,
    StrategyRegistry,
    SyncBalanceUseCase,
    SyncOHLCVUseCase,
    SyncPositionsUseCase,
)

trading_app = typer.Typer(help="取引・残高・OHLCV 関連コマンド")


def _make_exchange_client():
    """設定に基づいて取引所クライアントを生成するファクトリ。"""
    cfg = app_config.exchange
    if cfg.exchange_type == "gmo":
        return GmoCoinClient(api_key=cfg.gmo_api_key, api_secret=cfg.gmo_api_secret)
    # bybit fallback
    from src.infra.crypt.ccxt_client import CcxtClient

    return CcxtClient(cfg)


# ------------------------------------------------------------------
# setup-asset
# ------------------------------------------------------------------


async def _setup_asset(exchange_name: str, symbol: str, asset_type: str, sandbox: bool) -> None:
    at = AssetType(asset_type)
    async with AsyncSessionFactory() as session:
        exchange_repo = ExchangeRepositoryImpl(session)
        asset_repo = AssetRepositoryImpl(session)
        exchange = await exchange_repo.get_or_create(
            name=exchange_name,
            market_type=MarketType.CRYPTO,
            is_sandbox=sandbox,
        )
        asset = await asset_repo.get_or_create(
            exchange_id=exchange.id,
            symbol=symbol,
            asset_type=at,
        )
        await session.commit()
    typer.echo(f"exchange_id={exchange.id}  name={exchange.name}")
    typer.echo(f"asset_id={asset.id}  symbol={asset.symbol}  type={asset.asset_type.value}")
    typer.echo("\n次のコマンドで OHLCV を取得できます:")
    typer.echo(
        f"  uv run ccxt-crypt trading sync-ohlcv --asset-id {asset.id} --symbol {symbol} --timeframe 1d --limit 500"
    )


@trading_app.command("setup-asset")
def setup_asset(
    exchange: Annotated[str, typer.Option(help="取引所名 (例: bybit)")] = "bybit",
    symbol: Annotated[str, typer.Option(help="シンボル (例: BTC/USDT)")] = "BTC/USDT",
    asset_type: Annotated[str, typer.Option(help="アセット種別: crypto_spot / crypto_future")] = "crypto_spot",
    sandbox: Annotated[bool, typer.Option(help="サンドボックスかどうか")] = False,
) -> None:
    """取引所・アセットを DB に登録して asset_id を確認する。sync-ohlcv の前に実行する。"""
    asyncio.run(_setup_asset(exchange, symbol, asset_type, sandbox))


# ------------------------------------------------------------------
# sync-ohlcv
# ------------------------------------------------------------------


async def _sync_ohlcv(asset_id: int, symbol: str, timeframe: str, limit: int) -> None:
    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = SyncOHLCVUseCase(
            ccxt_client=client,
            ohlcv_repo=OHLCVRepositoryImpl(session),
        )
        count = await uc.run(asset_id=asset_id, symbol=symbol, timeframe=timeframe, limit=limit)
        await session.commit()
    typer.echo(f"Saved {count} candles (asset_id={asset_id}, symbol={symbol}, timeframe={timeframe})")


@trading_app.command("sync-ohlcv")
def sync_ohlcv(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
    timeframe: Annotated[str, typer.Option(help="時間軸")] = "1h",
    limit: Annotated[int, typer.Option(help="最大取得本数")] = 500,
) -> None:
    """取引所から OHLCV を同期して DB に保存する。"""
    asyncio.run(_sync_ohlcv(asset_id, symbol, timeframe, limit))


# ------------------------------------------------------------------
# sync-ohlcv-range  過去データ一括取得
# ------------------------------------------------------------------


async def _sync_ohlcv_range(
    asset_id: int,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    batch_size: int,
    interval_sec: float,
) -> None:
    from src.usecase.trading.sync_ohlcv import _tf_to_ms

    tf_ms = _tf_to_ms(timeframe)
    total_candles = int((end.replace(tzinfo=UTC) - start.replace(tzinfo=UTC)).total_seconds() * 1000 / tf_ms)

    typer.echo(f"取得開始: {symbol}  TF={timeframe}  {start:%Y-%m-%d} 〜 {end:%Y-%m-%d}")
    typer.echo(
        f"推定足数: {total_candles:,}  batch={batch_size}  推定リクエスト数: {total_candles // batch_size + 1:,}"
    )

    saved_ref = [0]

    def progress(fetched: int, total_saved: int) -> None:
        saved_ref[0] = total_saved
        pct = total_saved / max(total_candles, 1) * 100
        typer.echo(f"  保存済: {total_saved:,} / {total_candles:,} ({pct:.1f}%)  直近取得: {fetched} 本", err=False)

    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = SyncOHLCVUseCase(
            ccxt_client=client,
            ohlcv_repo=OHLCVRepositoryImpl(session),
        )
        total = await uc.run_range(
            asset_id=asset_id,
            symbol=symbol,
            timeframe=timeframe,
            start=start.replace(tzinfo=UTC),
            end=end.replace(tzinfo=UTC),
            batch_size=batch_size,
            interval_sec=interval_sec,
            progress_callback=progress,
        )
        await session.commit()

    typer.echo(f"\n完了: 合計 {total:,} 本を保存しました。")


@trading_app.command("sync-ohlcv-range")
def sync_ohlcv_range(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
    timeframe: Annotated[str, typer.Option(help="時間軸 (例: 1m / 5m / 1h / 1d)")] = "1d",
    start: Annotated[datetime, typer.Option(help="取得開始日 (例: 2022-01-01)")] = datetime(2022, 1, 1),
    end: Annotated[datetime, typer.Option(help="取得終了日 (例: 2024-12-31)")] = datetime(2024, 12, 31),
    batch_size: Annotated[int, typer.Option(help="1リクエストの取得本数 (Bybit上限: 200)")] = 200,
    interval_sec: Annotated[float, typer.Option(help="リクエスト間隔(秒) レートリミット対策")] = 0.3,
) -> None:
    """指定期間の OHLCV を全件取得して DB に保存する（大量ヒストリカルデータ用）。

    例 (1日足・3年分):
        uv run ccxt-crypt trading sync-ohlcv-range --asset-id 1 --symbol BTC/USDT --timeframe 1d --start 2022-01-01 --end 2024-12-31

    例 (1分足・1年分 ※時間がかかります):
        uv run ccxt-crypt trading sync-ohlcv-range --asset-id 1 --symbol BTC/USDT --timeframe 1m --start 2024-01-01 --end 2024-12-31
    """
    asyncio.run(_sync_ohlcv_range(asset_id, symbol, timeframe, start, end, batch_size, interval_sec))


# ------------------------------------------------------------------
# sync-balance
# ------------------------------------------------------------------


async def _sync_balance(account_id: int) -> None:
    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = SyncBalanceUseCase(
            ccxt_client=client,
            balance_repo=BalanceRepositoryImpl(session),
        )
        saved = await uc.run(account_id=account_id)
        await session.commit()
    typer.echo(f"Saved {len(saved)} balance entries (account_id={account_id})")
    for b in saved:
        typer.echo(f"  {b.currency}: total={b.total}  free={b.free}  used={b.used}")


@trading_app.command("sync-balance")
def sync_balance(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
) -> None:
    """取引所から残高を取得して DB に保存する。"""
    asyncio.run(_sync_balance(account_id))


# ------------------------------------------------------------------
# sync-positions
# ------------------------------------------------------------------


async def _sync_positions(account_id: int, exchange_id: int) -> None:
    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = SyncPositionsUseCase(
            ccxt_client=client,
            position_repo=PositionRepositoryImpl(session),
            asset_repo=AssetRepositoryImpl(session),
        )
        saved = await uc.run(account_id=account_id, exchange_id=exchange_id)
        await session.commit()
    typer.echo(f"Synced {len(saved)} positions (account_id={account_id})")
    for p in saved:
        typer.echo(f"  asset_id={p.asset_id}  side={p.side}  amount={p.amount}  entry={p.avg_entry_price}")


@trading_app.command("sync-positions")
def sync_positions(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
    exchange_id: Annotated[int, typer.Option("--exchange-id", help="DB 取引所 ID")],
) -> None:
    """取引所からポジションを取得して DB に反映する。"""
    asyncio.run(_sync_positions(account_id, exchange_id))


# ------------------------------------------------------------------
# show-balance
# ------------------------------------------------------------------


async def _show_balance(account_id: int) -> None:
    async with AsyncSessionFactory() as session:
        repo = BalanceRepositoryImpl(session)
        balances = await repo.find_latest(account_id=account_id)
    if not balances:
        typer.echo(f"No balance records found (account_id={account_id})")
        return
    typer.echo(f"Latest balance (account_id={account_id}):")
    for b in balances:
        typer.echo(f"  {b.currency}: total={b.total}  free={b.free}  used={b.used}")


@trading_app.command("show-balance")
def show_balance(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
) -> None:
    """DB から最新残高を表示する。"""
    asyncio.run(_show_balance(account_id))


# ------------------------------------------------------------------
# show-ohlcv
# ------------------------------------------------------------------


async def _show_ohlcv(asset_id: int, timeframe: str, limit: int) -> None:
    from datetime import datetime, timedelta

    async with AsyncSessionFactory() as session:
        repo = OHLCVRepositoryImpl(session)
        since = datetime.now(tz=UTC) - timedelta(days=365)
        candles = await repo.find(asset_id=asset_id, timeframe=timeframe, since=since)
    candles = candles[-limit:]
    if not candles:
        typer.echo(f"No OHLCV records found (asset_id={asset_id}, timeframe={timeframe})")
        return
    typer.echo(f"OHLCV (asset_id={asset_id}, timeframe={timeframe}, last {len(candles)} bars):")
    for c in candles:
        typer.echo(f"  {c.ts}  O={c.open}  H={c.high}  L={c.low}  C={c.close}  V={c.volume}")


@trading_app.command("show-ohlcv")
def show_ohlcv(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    timeframe: Annotated[str, typer.Option(help="時間軸")] = "1h",
    limit: Annotated[int, typer.Option(help="表示件数")] = 10,
) -> None:
    """DB から OHLCV を表示する。"""
    asyncio.run(_show_ohlcv(asset_id, timeframe, limit))


# ------------------------------------------------------------------
# backtest
# ------------------------------------------------------------------


async def _backtest(
    asset_id: int,
    strategy: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    window: int,
    step: int,
    capital: float,
    fee: float,
    plot: bool,
    save_plot: str | None,
) -> None:
    async with AsyncSessionFactory() as session:
        uc = RunBacktestUseCase(
            ohlcv_repo=OHLCVRepositoryImpl(session),
            registry=StrategyRegistry.build_default(),
        )
        result = await uc.run(
            RunBacktestInput(
                asset_id=asset_id,
                strategy_name=strategy,
                timeframe=timeframe,
                start=start.replace(tzinfo=UTC),
                end=end.replace(tzinfo=UTC),
                window=window,
                step=step,
                initial_capital=capital,
                fee_rate=fee,
            )
        )

    if not result.trades:
        typer.echo("バックテスト結果: トレードなし (データ不足 or シグナル未発生)")
        return

    m = result.metrics

    typer.echo(f"\n{'=' * 50}")
    typer.echo(f"バックテスト結果  strategy={result.strategy_name}  asset_id={result.asset_id}")
    typer.echo(f"期間: {result.start:%Y-%m-%d} 〜 {result.end:%Y-%m-%d}  TF={result.timeframe}  window={window}")
    typer.echo(f"{'=' * 50}")
    typer.echo(f"  トータルリターン : {m.total_return_pct:+.2f}%")
    typer.echo(f"  最大ドローダウン : -{m.max_drawdown_pct:.2f}%")
    typer.echo(f"  シャープレシオ   : {m.sharpe_ratio:.3f}")
    typer.echo(f"  トレード数       : {m.num_trades}")
    typer.echo(f"  勝率             : {m.win_rate * 100:.1f}%")
    typer.echo(f"  平均損益         : {m.avg_pnl_pct:+.3f}%/trade")
    typer.echo(f"  最終資産         : {result.final_equity:,.2f}  (初期: {result.initial_capital:,.2f})")
    typer.echo(f"{'=' * 50}")

    typer.echo("\nトレード一覧 (最新 10 件):")
    for t in result.trades[-10:]:
        icon = "+" if t.is_win else "-"
        typer.echo(
            f"  [{icon}] {t.direction.value:<5}  "
            f"{t.entry_ts:%Y-%m-%d %H:%M} → {t.exit_ts:%Y-%m-%d %H:%M}  "
            f"entry={t.entry_price:.4f}  exit={t.exit_price:.4f}  "
            f"pnl={t.pnl_pct * 100:+.3f}%"
        )

    if plot or save_plot:
        from src.infra.visualization.backtest_plotter import BacktestPlotter

        plotter = BacktestPlotter()
        plotter.plot(result, save_path=save_plot, show=plot)
        if save_plot:
            typer.echo(f"\nチャートを保存しました: {save_plot}")


@trading_app.command("backtest")
def backtest(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    strategy: Annotated[str, typer.Option(help="戦略名 (lppls / lead_lag / ensemble など)")] = "lppls",
    timeframe: Annotated[str, typer.Option(help="時間軸 (1m / 5m / 1h / 1d など)")] = "1d",
    start: Annotated[datetime, typer.Option(help="開始日時 (例: 2023-01-01)")] = datetime(2023, 1, 1),
    end: Annotated[datetime, typer.Option(help="終了日時 (例: 2023-12-31)")] = datetime(2023, 12, 31),
    window: Annotated[int, typer.Option(help="ローリングウィンドウ足数")] = 252,
    step: Annotated[int, typer.Option(help="何足ごとにシグナルを計算するか (LPPLS は重いので 24 推奨)")] = 1,
    capital: Annotated[float, typer.Option(help="初期資本")] = 10_000.0,
    fee: Annotated[float, typer.Option(help="片道フィー率 (例: 0.001 = 0.1%)")] = 0.001,
    plot: Annotated[bool, typer.Option("--plot/--no-plot", help="チャートを画面表示する")] = False,
    save_plot: Annotated[
        str | None, typer.Option("--save-plot", help="チャートを PNG 保存するパス (例: result.png)")
    ] = None,
) -> None:
    """ウォークフォワード方式でバックテストを実行し結果を表示する。

    事前に `trading sync-ohlcv-range` でデータを取得しておく必要があります。

    例:
        uv run ccxt-crypt trading backtest --asset-id 1 --strategy lppls --timeframe 1h --start 2024-01-01 --end 2026-04-17 --window 500
        uv run ccxt-crypt trading backtest --asset-id 1 --strategy lppls --timeframe 1h --start 2024-01-01 --end 2026-04-17 --window 500 --plot
        uv run ccxt-crypt trading backtest --asset-id 1 --strategy lppls --timeframe 1h --start 2024-01-01 --end 2026-04-17 --window 500 --save-plot result.png
    """
    asyncio.run(_backtest(asset_id, strategy, timeframe, start, end, window, step, capital, fee, plot, save_plot))


# ------------------------------------------------------------------
# place-order
# ------------------------------------------------------------------


async def _place_order(
    account_id: int,
    asset_id: int,
    symbol: str,
    side: str,
    order_type: str,
    amount: float,
    price: float | None,
    strategy_run_id: int | None,
) -> None:
    from decimal import Decimal

    from src.domain.enums.trading import OrderSide, OrderType
    from src.infra.database.trading import OrderRepositoryImpl

    inp = PlaceOrderInput(
        account_id=account_id,
        asset_id=asset_id,
        symbol=symbol,
        side=OrderSide(side.lower()),
        order_type=OrderType(order_type.lower()),
        amount=Decimal(str(amount)),
        price=Decimal(str(price)) if price is not None else None,
        strategy_run_id=strategy_run_id,
    )

    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = PlaceOrderUseCase(
            ccxt_client=client,
            order_repo=OrderRepositoryImpl(session),
            notifier=SlackNotifier(app_config.slack),
        )
        order = await uc.run(inp)
        await session.commit()

    typer.echo("注文を発行しました:")
    typer.echo(f"  DB id             : {order.id}")
    typer.echo(f"  exchange_order_id : {order.exchange_order_id}")
    typer.echo(f"  side              : {order.side.value}  type={order.order_type.value}")
    typer.echo(f"  amount            : {order.amount}  price={order.price if order.price else 'market'}")
    typer.echo(f"  status            : {order.status.value}")
    typer.echo(
        f"  filled            : {order.filled_amount}  avg_price={order.avg_fill_price if order.avg_fill_price else '-'}"
    )


@trading_app.command("place-order")
def place_order(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
    amount: Annotated[float, typer.Option(help="発注数量")],
    side: Annotated[str, typer.Option(help="売買方向: buy / sell")] = "buy",
    order_type: Annotated[str, typer.Option("--type", help="注文種別: market / limit / stop / stop_limit")] = "market",
    price: Annotated[float | None, typer.Option(help="指値価格 (成行は省略)")] = None,
    strategy_run_id: Annotated[int | None, typer.Option("--strategy-run-id", help="紐付ける戦略実行 ID")] = None,
) -> None:
    """取引所へ注文を発行し DB に記録する。

    例 (成行買い):
        uv run ccxt-crypt trading place-order --account-id 1 --asset-id 1 --symbol BTC/USDT --side buy --type market --amount 0.001

    例 (指値売り):
        uv run ccxt-crypt trading place-order --account-id 1 --asset-id 1 --symbol BTC/USDT --side sell --type limit --amount 0.001 --price 100000
    """
    asyncio.run(_place_order(account_id, asset_id, symbol, side, order_type, amount, price, strategy_run_id))


# ------------------------------------------------------------------
# poll-order
# ------------------------------------------------------------------


async def _poll_order(exchange_order_id: str, symbol: str) -> None:
    from src.infra.database.trading import OrderRepositoryImpl

    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = PollOrderUseCase(
            ccxt_client=client,
            order_repo=OrderRepositoryImpl(session),
        )
        order = await uc.run(PollOrderInput(exchange_order_id=exchange_order_id, symbol=symbol))
        await session.commit()

    typer.echo("注文状態を更新しました:")
    typer.echo(f"  exchange_order_id : {order.exchange_order_id}")
    typer.echo(f"  status            : {order.status.value}")
    typer.echo(
        f"  filled            : {order.filled_amount}  avg_price={order.avg_fill_price if order.avg_fill_price else '-'}"
    )
    typer.echo(
        f"  fee               : {order.fee if order.fee else '-'}  {order.fee_currency if order.fee_currency else ''}"
    )


@trading_app.command("poll-order")
def poll_order(
    exchange_order_id: Annotated[str, typer.Option("--exchange-order-id", help="取引所の注文 ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
) -> None:
    """取引所から注文の最新状態を取得して DB を更新する。

    例:
        uv run ccxt-crypt trading poll-order --exchange-order-id 12345 --symbol BTC/USDT
    """
    asyncio.run(_poll_order(exchange_order_id, symbol))


# ------------------------------------------------------------------
# cancel-order
# ------------------------------------------------------------------


async def _cancel_order(exchange_order_id: str, symbol: str) -> None:
    from src.infra.database.trading import OrderRepositoryImpl

    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = CancelOrderUseCase(
            ccxt_client=client,
            order_repo=OrderRepositoryImpl(session),
            notifier=SlackNotifier(app_config.slack),
        )
        order = await uc.run(CancelOrderInput(exchange_order_id=exchange_order_id, symbol=symbol))
        await session.commit()

    typer.echo("注文をキャンセルしました:")
    typer.echo(f"  exchange_order_id : {order.exchange_order_id}")
    typer.echo(f"  status            : {order.status.value}")
    typer.echo(f"  closed_at         : {order.closed_at}")


@trading_app.command("cancel-order")
def cancel_order(
    exchange_order_id: Annotated[str, typer.Option("--exchange-order-id", help="取引所の注文 ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
) -> None:
    """未約定注文をキャンセルして DB ステータスを CANCELED に更新する。

    例:
        uv run ccxt-crypt trading cancel-order --exchange-order-id 12345 --symbol BTC/USDT
    """
    asyncio.run(_cancel_order(exchange_order_id, symbol))


# ------------------------------------------------------------------
# show-orders
# ------------------------------------------------------------------


async def _show_orders(account_id: int) -> None:
    from src.infra.database.trading import OrderRepositoryImpl

    async with AsyncSessionFactory() as session:
        repo = OrderRepositoryImpl(session)
        orders = await repo.find_open(account_id=account_id)

    if not orders:
        typer.echo(f"未約定注文なし (account_id={account_id})")
        return

    typer.echo(f"未約定注文一覧 (account_id={account_id}):")
    for o in orders:
        typer.echo(
            f"  [{o.id}] {o.side.value:<4} {o.order_type.value:<10} "
            f"amount={o.amount}  price={o.price if o.price else 'market'}  "
            f"exchange_id={o.exchange_order_id}  placed={o.placed_at:%Y-%m-%d %H:%M}"
        )


@trading_app.command("show-orders")
def show_orders(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
) -> None:
    """指定口座の未約定注文一覧を表示する。

    例:
        uv run ccxt-crypt trading show-orders --account-id 1
    """
    asyncio.run(_show_orders(account_id))


# ------------------------------------------------------------------
# live-trade
# ------------------------------------------------------------------


async def _live_trade(
    account_id: int,
    asset_id: int,
    symbol: str,
    quote_currency: str,
    strategy: str,
    timeframe: str,
    window: int,
    interval: float,
    max_position_pct: float,
    stop_loss_pct: float,
    take_profit_pct: float,
    max_drawdown_pct: float,
) -> None:
    import logging

    from src.infra.database.trading import BalanceRepositoryImpl, OHLCVRepositoryImpl, OrderRepositoryImpl

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    risk = RiskConfig(
        max_position_pct=max_position_pct,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        max_drawdown_pct=max_drawdown_pct,
    )

    config = LiveTradeConfig(
        account_id=account_id,
        asset_id=asset_id,
        symbol=symbol,
        quote_currency=quote_currency,
        strategy_name=strategy,
        timeframe=timeframe,
        window=window,
        interval_sec=interval,
        risk=risk,
    )

    typer.echo("ライブトレーディング開始")
    typer.echo(f"  symbol        : {symbol}  ({quote_currency}建て)")
    typer.echo(f"  strategy      : {strategy}  TF={timeframe}  window={window}  interval={interval}s")
    typer.echo(f"  max_pos_pct   : {max_position_pct * 100:.0f}%")
    typer.echo(
        f"  stop_loss     : {stop_loss_pct * 100:.1f}%  take_profit: {take_profit_pct * 100:.1f}%  max_DD: {max_drawdown_pct * 100:.0f}%"
    )
    typer.echo("Ctrl+C で停止します。\n")

    notifier = SlackNotifier(app_config.slack)

    async with AsyncSessionFactory() as session, _make_exchange_client() as client:
        uc = RunLiveUseCase(
            ccxt_client=client,
            ohlcv_repo=OHLCVRepositoryImpl(session),
            order_repo=OrderRepositoryImpl(session),
            balance_repo=BalanceRepositoryImpl(session),
            registry=StrategyRegistry.build_default(),
            notifier=notifier,
        )
        await uc.run(config)


@trading_app.command("live-trade")
def live_trade(
    account_id: Annotated[int, typer.Option("--account-id", help="DB 口座 ID")],
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    symbol: Annotated[str, typer.Option(help="取引所シンボル (例: BTC/USDT)")],
    quote_currency: Annotated[str, typer.Option("--quote", help="建値通貨 (例: USDT)")],
    strategy: Annotated[str, typer.Option(help="戦略名 (lppls / lead_lag / ensemble など)")] = "ensemble",
    timeframe: Annotated[str, typer.Option(help="時間軸 (1m / 5m / 1h / 1d など)")] = "1h",
    window: Annotated[int, typer.Option(help="戦略に渡すローリングウィンドウ足数")] = 200,
    interval: Annotated[float, typer.Option(help="ループ間隔(秒)。1h足なら 3600 推奨")] = 3600.0,
    max_position_pct: Annotated[
        float, typer.Option("--max-pos-pct", help="残高の何%をポジションに使うか (0〜1)")
    ] = 0.1,
    stop_loss_pct: Annotated[float, typer.Option("--stop-loss", help="損切りライン (例: 0.02 = 2%)")] = 0.02,
    take_profit_pct: Annotated[float, typer.Option("--take-profit", help="利確ライン (例: 0.04 = 4%)")] = 0.04,
    max_drawdown_pct: Annotated[
        float, typer.Option("--max-dd", help="最大ドローダウン超過で自動停止 (例: 0.15 = 15%)")
    ] = 0.15,
) -> None:
    """シグナルを定期計算し、リスク管理しながら自動売買するライブトレーディングを開始する。

    事前に以下が必要:
      1. `trading setup-asset` でアセットを DB 登録
      2. `trading sync-ohlcv-range` で初期 OHLCV を取得
      3. `trading sync-balance` で残高を DB に保存
      4. .env に取引所 API キー・SLACK_WEBHOOK_URL を設定

    例 (1時間足・ensemble・リスク設定あり):
        uv run ccxt-crypt trading live-trade \\
          --account-id 1 --asset-id 1 --symbol BTC/USDT --quote USDT \\
          --strategy ensemble --timeframe 1h --interval 3600 \\
          --max-pos-pct 0.1 --stop-loss 0.02 --take-profit 0.04 --max-dd 0.15

    停止: Ctrl+C（未約定注文がある場合は自動でキャンセルします）
    """
    asyncio.run(
        _live_trade(
            account_id,
            asset_id,
            symbol,
            quote_currency,
            strategy,
            timeframe,
            window,
            interval,
            max_position_pct,
            stop_loss_pct,
            take_profit_pct,
            max_drawdown_pct,
        )
    )


# ------------------------------------------------------------------
# optimize
# ------------------------------------------------------------------


def _parse_grid_param(specs: list[str]) -> dict[str, list]:
    """'window_days=100,200,252' 形式の文字列を dict に変換する。

    値は int / float / str を自動判定する。
    """
    grid: dict[str, list] = {}
    for spec in specs:
        name, raw_values = spec.split("=", 1)
        parsed: list = []
        for v in raw_values.split(","):
            v = v.strip()
            try:
                parsed.append(int(v))
                continue
            except ValueError:
                pass
            try:
                parsed.append(float(v))
                continue
            except ValueError:
                pass
            parsed.append(v)
        grid[name.strip()] = parsed
    return grid


def _parse_optuna_param(specs: list[str]) -> dict[str, dict]:
    """'window_days=int:50:300' / 'threshold=float:0.5:0.9' / 'tf=categorical:1h,4h,1d' 形式を変換する。"""
    space: dict[str, dict] = {}
    for spec in specs:
        name, raw = spec.split("=", 1)
        parts = raw.split(":")
        ptype = parts[0].strip()
        if ptype == "int":
            space[name.strip()] = {"type": "int", "low": int(parts[1]), "high": int(parts[2])}
        elif ptype == "float":
            space[name.strip()] = {"type": "float", "low": float(parts[1]), "high": float(parts[2])}
        elif ptype == "categorical":
            choices: list = []
            for v in parts[1].split(","):
                v = v.strip()
                try:
                    choices.append(int(v))
                    continue
                except ValueError:
                    pass
                try:
                    choices.append(float(v))
                    continue
                except ValueError:
                    pass
                choices.append(v)
            space[name.strip()] = {"type": "categorical", "choices": choices}
        else:
            raise ValueError(f"未対応の型: {ptype!r}。int / float / categorical を使ってください。")
    return space


async def _optimize(
    asset_id: int,
    strategy: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    window: int,
    step: int,
    capital: float,
    fee: float,
    metric: str,
    optimizer_name: str,
    params: list[str],
    n_trials: int,
    seed: int | None,
    top_n: int,
) -> None:
    import logging

    from src.infra.database.trading import OHLCVRepositoryImpl

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    obj_metric = ObjectiveMetric(metric)

    # Optimizer を組み立てる
    if optimizer_name == "grid":
        from src.infra.optimizer import GridSearchOptimizer

        grid = _parse_grid_param(params)
        optimizer = GridSearchOptimizer(param_grid=grid)
        typer.echo(f"グリッドサーチ: {optimizer.total_trials} 通りを試行します")
    elif optimizer_name == "random":
        from src.infra.optimizer import RandomSearchOptimizer

        space = _parse_grid_param(params)
        optimizer = RandomSearchOptimizer(param_space=space, n_trials=n_trials, seed=seed)
        typer.echo(f"ランダムサーチ: {n_trials} 試行")
    elif optimizer_name == "optuna":
        from src.infra.optimizer.optuna_optimizer import OptunaOptimizer

        space = _parse_optuna_param(params)
        optimizer = OptunaOptimizer(param_space=space, n_trials=n_trials, seed=seed)
        typer.echo(f"Optuna（ベイズ最適化）: {n_trials} 試行")
    else:
        typer.echo(f"未知の optimizer: {optimizer_name!r}。grid / random / optuna を指定してください。", err=True)
        raise typer.Exit(1)

    typer.echo(f"最適化開始: strategy={strategy}  asset_id={asset_id}  metric={metric}\n")

    async with AsyncSessionFactory() as session:
        uc = OptimizeStrategyUseCase(
            ohlcv_repo=OHLCVRepositoryImpl(session),
            registry=StrategyRegistry.build_default(),
        )
        result = await uc.run(
            OptimizeInput(
                asset_id=asset_id,
                strategy_name=strategy,
                timeframe=timeframe,
                start=start.replace(tzinfo=UTC),
                end=end.replace(tzinfo=UTC),
                window=window,
                step=step,
                initial_capital=capital,
                fee_rate=fee,
                metric=obj_metric,
            ),
            optimizer=optimizer,
        )

    # 結果表示
    typer.echo(f"\n{'=' * 55}")
    typer.echo(f"最適化完了  strategy={result.strategy_name}  trials={result.total_trials}")
    typer.echo(f"{'=' * 55}")
    typer.echo(f"  最良スコア ({metric}): {result.best_score:.4f}")
    typer.echo(f"  最良パラメータ: {result.best_params}")

    typer.echo(f"\nTop {top_n} 試行:")
    sorted_trials = sorted(result.trials, key=lambda t: t.score, reverse=True)[:top_n]
    for t in sorted_trials:
        m = t.metrics
        typer.echo(
            f"  [trial {t.trial_id:>3}] score={t.score:+.4f}  "
            f"ret={m.total_return_pct:+.2f}%  sharpe={m.sharpe_ratio:.3f}  "
            f"dd={m.max_drawdown_pct:.2f}%  trades={m.num_trades}  "
            f"params={t.params}"
        )
    typer.echo(f"{'=' * 55}")


@trading_app.command("optimize")
def optimize(
    asset_id: Annotated[int, typer.Option("--asset-id", help="DB アセット ID")],
    strategy: Annotated[str, typer.Option(help="戦略名 (lppls / lead_lag / ensemble など)")],
    params: Annotated[list[str], typer.Option("--param", help="パラメータ指定（複数可）")],
    optimizer_name: Annotated[str, typer.Option("--optimizer", help="最適化エンジン: grid / random / optuna")] = "grid",
    timeframe: Annotated[str, typer.Option(help="時間軸")] = "1d",
    start: Annotated[datetime, typer.Option(help="バックテスト開始日")] = datetime(2022, 1, 1),
    end: Annotated[datetime, typer.Option(help="バックテスト終了日")] = datetime(2023, 12, 31),
    window: Annotated[int, typer.Option(help="ローリングウィンドウ足数")] = 252,
    step: Annotated[int, typer.Option(help="シグナル計算ステップ")] = 1,
    capital: Annotated[float, typer.Option(help="初期資本")] = 10_000.0,
    fee: Annotated[float, typer.Option(help="片道フィー率")] = 0.001,
    metric: Annotated[str, typer.Option(help="評価指標: sharpe / total_return / calmar / win_rate")] = "sharpe",
    n_trials: Annotated[int, typer.Option("--n-trials", help="random / optuna の試行回数")] = 50,
    seed: Annotated[int | None, typer.Option(help="乱数シード（再現性用）")] = None,
    top_n: Annotated[int, typer.Option("--top-n", help="上位何件を表示するか")] = 5,
) -> None:
    """戦略パラメータを最適化してベストな組み合わせを探す。

    グリッドサーチ (grid):
        --param "window_days=100,200,252" --param "short_threshold=0.6,0.7,0.8"

    ランダムサーチ (random):
        --optimizer random --n-trials 30 --param "window_days=100,150,200,252,300"

    Optuna ベイズ最適化 (optuna):
        --optimizer optuna --n-trials 100 \\
        --param "window_days=int:50:300" \\
        --param "short_threshold=float:0.5:0.9"

    例（LPPLSをグリッドサーチ・シャープ最大化）:
        uv run ccxt-crypt trading optimize \\
          --asset-id 1 --strategy lppls --timeframe 1d \\
          --param "window_days=100,150,200,252" \\
          --param "short_threshold=0.6,0.7,0.8" \\
          --metric sharpe --start 2022-01-01 --end 2023-12-31
    """
    asyncio.run(
        _optimize(
            asset_id,
            strategy,
            timeframe,
            start,
            end,
            window,
            step,
            capital,
            fee,
            metric,
            optimizer_name,
            params,
            n_trials,
            seed,
            top_n,
        )
    )
