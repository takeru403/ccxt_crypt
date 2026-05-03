"""initial_schema

Revision ID: b5010162a490
Revises:
Create Date: 2026-04-16 11:59:22.825646

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b5010162a490"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _e(name: str) -> postgresql.ENUM:
    """既作成済みの Enum 型を参照するだけ（create_type=False）。"""
    return postgresql.ENUM(name=name, create_type=False)


def upgrade() -> None:
    # ---------- Enum types ----------
    # asyncpg では checkfirst=True が効かないため、DO ブロックで冪等に作成する。
    enum_defs = [
        ("market_type", "crypto", "stock", "fx"),
        ("asset_type", "crypto_spot", "crypto_future", "stock", "fx"),
        ("account_type", "spot", "future", "margin", "cash"),
        ("order_side", "buy", "sell"),
        ("order_type", "market", "limit", "stop", "stop_limit"),
        ("order_status", "open", "closed", "canceled", "rejected", "expired"),
        ("position_side", "long", "short", "flat"),
        ("run_status", "running", "stopped", "error"),
        ("fetch_method", "rss", "api", "playwright", "maxun"),
        ("content_type", "article", "press_release", "social", "regulatory"),
        ("market_scope", "single_asset", "exchange_specific", "macro", "regulation"),
        ("importance_level", "low", "normal", "high", "critical"),
        ("news_direction", "bullish", "bearish", "neutral"),
        ("news_novelty", "low", "normal", "high"),
        (
            "event_type",
            "regulation",
            "hack_exploit",
            "etf_approval",
            "partnership",
            "upgrade_fork",
            "market_general",
            "none",
        ),
    ]
    for name, *values in enum_defs:
        quoted = ", ".join(f"'{v}'" for v in values)
        op.execute(
            sa.text(
                f"DO $$ BEGIN "
                f"  CREATE TYPE {name} AS ENUM ({quoted}); "
                f"EXCEPTION WHEN duplicate_object THEN NULL; "
                f"END $$;"
            )
        )

    # ---------- exchanges ----------
    op.create_table(
        "exchanges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False, unique=True),
        sa.Column("market_type", _e("market_type"), nullable=False),
        sa.Column("is_sandbox", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
    )

    # ---------- assets ----------
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exchange_id", sa.Integer(), sa.ForeignKey("exchanges.id"), nullable=False),
        sa.Column("asset_type", _e("asset_type"), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("base_asset", sa.String(20)),
        sa.Column("quote_asset", sa.String(20)),
        sa.Column("tick_size", sa.Numeric(20, 10)),
        sa.Column("lot_size", sa.Numeric(20, 10)),
        sa.UniqueConstraint("exchange_id", "symbol"),
    )

    # ---------- ohlcv ----------
    op.create_table(
        "ohlcv",
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("timeframe", sa.String(5), nullable=False),
        sa.Column("ts", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("open", sa.Numeric(20, 8), nullable=False),
        sa.Column("high", sa.Numeric(20, 8), nullable=False),
        sa.Column("low", sa.Numeric(20, 8), nullable=False),
        sa.Column("close", sa.Numeric(20, 8), nullable=False),
        sa.Column("volume", sa.Numeric(30, 8), nullable=False),
        sa.PrimaryKeyConstraint("asset_id", "timeframe", "ts"),
    )
    op.create_index("idx_ohlcv_asset_tf_ts", "ohlcv", ["asset_id", "timeframe", "ts"])

    # ---------- accounts ----------
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exchange_id", sa.Integer(), sa.ForeignKey("exchanges.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("account_type", _e("account_type"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
    )

    # ---------- balances ----------
    op.create_table(
        "balances",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("currency", sa.String(20), nullable=False),
        sa.Column("total", sa.Numeric(30, 8), nullable=False),
        sa.Column("free", sa.Numeric(30, 8), nullable=False),
        sa.Column("used", sa.Numeric(30, 8), nullable=False),
        sa.Column("recorded_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_balances_account_ts", "balances", ["account_id", "recorded_at"])

    # ---------- strategies ----------
    op.create_table(
        "strategies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("description", sa.Text()),
        sa.Column("params", postgresql.JSONB()),
    )

    # ---------- strategy_runs ----------
    op.create_table(
        "strategy_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("strategy_id", sa.Integer(), sa.ForeignKey("strategies.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("status", _e("run_status"), nullable=False, server_default="running"),
        sa.Column("params_snapshot", postgresql.JSONB()),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.Column("stopped_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("error_msg", sa.Text()),
    )

    # ---------- orders ----------
    op.create_table(
        "orders",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("exchange_order_id", sa.String(100)),
        sa.Column("side", _e("order_side"), nullable=False),
        sa.Column("order_type", _e("order_type"), nullable=False),
        sa.Column("status", _e("order_status"), nullable=False, server_default="open"),
        sa.Column("amount", sa.Numeric(30, 8), nullable=False),
        sa.Column("price", sa.Numeric(20, 8)),
        sa.Column("filled_amount", sa.Numeric(30, 8), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_fill_price", sa.Numeric(20, 8)),
        sa.Column("fee", sa.Numeric(20, 8)),
        sa.Column("fee_currency", sa.String(20)),
        sa.Column("strategy_run_id", sa.BigInteger(), sa.ForeignKey("strategy_runs.id")),
        sa.Column("placed_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.Column("closed_at", sa.TIMESTAMP(timezone=True)),
    )
    op.create_index("idx_orders_account", "orders", ["account_id", "status"])
    op.create_index("idx_orders_exchange", "orders", ["exchange_order_id"])

    # ---------- trades ----------
    op.create_table(
        "trades",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("exchange_trade_id", sa.String(100)),
        sa.Column("price", sa.Numeric(20, 8), nullable=False),
        sa.Column("amount", sa.Numeric(30, 8), nullable=False),
        sa.Column("fee", sa.Numeric(20, 8)),
        sa.Column("fee_currency", sa.String(20)),
        sa.Column("executed_at", sa.TIMESTAMP(timezone=True), nullable=False),
    )

    # ---------- positions ----------
    op.create_table(
        "positions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("side", _e("position_side"), nullable=False),
        sa.Column("amount", sa.Numeric(30, 8), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_entry_price", sa.Numeric(20, 8)),
        sa.Column("unrealized_pnl", sa.Numeric(20, 8)),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("account_id", "asset_id"),
    )

    # ---------- lppls_states ----------
    op.create_table(
        "lppls_states",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("timeframe", sa.String(5), nullable=False),
        sa.Column("computed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("window_start", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("window_end", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("bubble_confidence", sa.Numeric(5, 4)),
        sa.Column("tc_estimate", sa.TIMESTAMP(timezone=True)),
        sa.Column("oscillation_phase", sa.Numeric(8, 4)),
        sa.Column("fit_residual", sa.Numeric(12, 8)),
        sa.Column("params", postgresql.JSONB()),
        sa.Column("is_valid", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_index("idx_lppls_asset_ts", "lppls_states", ["asset_id", "computed_at"])

    # ---------- raw_news ----------
    op.create_table(
        "raw_news",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("fetch_method", _e("fetch_method"), nullable=False),
        sa.Column("external_id", sa.String(255)),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=False),
        sa.Column("ingested_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index(
        "idx_raw_news_source_ext",
        "raw_news",
        ["source_name", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )

    # ---------- normalized_news ----------
    op.create_table(
        "normalized_news",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("raw_id", sa.BigInteger(), sa.ForeignKey("raw_news.id"), nullable=False),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("fetch_method", _e("fetch_method"), nullable=False),
        sa.Column("source_published_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("ingested_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("first_seen_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("canonical_url", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("language", sa.String(2), nullable=False, server_default="en"),
        sa.Column("content_type", _e("content_type"), nullable=False, server_default="article"),
        sa.Column("market_scope", _e("market_scope"), nullable=False, server_default="single_asset"),
        sa.Column("importance_hint", _e("importance_level"), nullable=False, server_default="normal"),
        sa.Column("raw_sentiment", sa.String(20)),
        sa.Column("source_domain", sa.String(100)),
        sa.Column("event_key", sa.String(64)),
    )
    op.create_index("idx_normalized_news_hash", "normalized_news", ["content_hash"], unique=True)
    op.create_index("idx_normalized_news_published", "normalized_news", ["source_published_at"])
    op.create_index("idx_normalized_news_ingested", "normalized_news", ["ingested_at"])

    # ---------- normalized_news_assets (join table) ----------
    op.create_table(
        "normalized_news_assets",
        sa.Column(
            "news_id", sa.BigInteger(), sa.ForeignKey("normalized_news.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), primary_key=True),
    )

    # ---------- news_analysis ----------
    op.create_table(
        "news_analysis",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("news_id", sa.BigInteger(), sa.ForeignKey("normalized_news.id"), nullable=False),
        sa.Column("strategy_run_id", sa.BigInteger(), sa.ForeignKey("strategy_runs.id")),
        sa.Column("llm_model", sa.String(60), nullable=False),
        sa.Column("direction", _e("news_direction"), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("novelty", _e("news_novelty"), nullable=False, server_default="normal"),
        sa.Column("market_scope", _e("market_scope"), nullable=False),
        sa.Column("event_type", _e("event_type"), nullable=False, server_default="none"),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("analyzed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )


def downgrade() -> None:
    op.drop_table("news_analysis")
    op.drop_table("normalized_news_assets")
    op.drop_table("normalized_news")
    op.drop_index("idx_raw_news_source_ext", table_name="raw_news")
    op.drop_table("raw_news")
    op.drop_index("idx_lppls_asset_ts", table_name="lppls_states")
    op.drop_table("lppls_states")
    op.drop_table("positions")
    op.drop_table("trades")
    op.drop_index("idx_orders_exchange", table_name="orders")
    op.drop_index("idx_orders_account", table_name="orders")
    op.drop_table("orders")
    op.drop_table("strategy_runs")
    op.drop_table("strategies")
    op.drop_index("idx_balances_account_ts", table_name="balances")
    op.drop_table("balances")
    op.drop_table("accounts")
    op.drop_index("idx_ohlcv_asset_tf_ts", table_name="ohlcv")
    op.drop_table("ohlcv")
    op.drop_table("assets")
    op.drop_table("exchanges")

    for name in [
        "event_type",
        "news_novelty",
        "news_direction",
        "importance_level",
        "market_scope",
        "content_type",
        "fetch_method",
        "run_status",
        "position_side",
        "order_status",
        "order_type",
        "order_side",
        "account_type",
        "asset_type",
        "market_type",
    ]:
        op.execute(sa.text(f"DROP TYPE IF EXISTS {name}"))
