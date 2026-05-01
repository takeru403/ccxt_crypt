"""CLI アプリケーション定義。

使用例:
    uv run ccxt-crypt trading sync-ohlcv --asset-id 1 --symbol BTC/USDT --timeframe 1h
    uv run ccxt-crypt trading sync-balance --account-id 1
    uv run ccxt-crypt trading sync-positions --account-id 2 --exchange-id 1
    uv run ccxt-crypt trading show-balance --account-id 1
    uv run ccxt-crypt trading show-ohlcv --asset-id 1 --timeframe 1h --limit 10
    uv run ccxt-crypt news register-scraper --source CoinDesk --base-url https://coindesk.com --url https://www.coindesk.com/arc/outboundfeeds/rss --fetch-method rss
    uv run ccxt-crypt news register-scraper --source CoinDesk --base-url https://coindesk.com --url https://coindesk.com/markets --fetch-method maxun
    uv run ccxt-crypt news sync-news
    uv run ccxt-crypt news sync-news --source coindesk --symbols BTC --symbols ETH
    uv run ccxt-crypt news measure-impact --asset-id 1
    uv run ccxt-crypt news show-scrapers
"""

import typer

from src.cli.news import news_app
from src.cli.trading import trading_app

app = typer.Typer(
    name="ccxt-crypt",
    help="ccxt_crypt CLI — 暗号通貨自動取引ボット管理ツール",
    no_args_is_help=True,
)

app.add_typer(trading_app, name="trading")
app.add_typer(news_app, name="news")
