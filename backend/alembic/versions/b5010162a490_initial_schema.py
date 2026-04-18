"""initial_schema

Revision ID: b5010162a490
Revises:
Create Date: 2026-04-16 11:59:22.825646

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b5010162a490"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------- Enum types ----------
    market_type = postgresql.ENUM("crypto", "stock", "fx", name="market_type")
    asset_type = postgresql.ENUM(
        "crypto_spot", "crypto_future", "stock", "fx", name="asset_type"
    )
    account_type = postgresql.ENUM(
        "spot", "future", "margin", "cash", name="account_type"
    )
    order_side = postgresql.ENUM("buy", "sell", name="order_side")
    order_type_enum = postgresql.ENUM(
        "market", "limit", "stop", "stop_limit", name="order_type"
    )
    order_status = postgresql.ENUM(
        "open", "closed", "canceled", "rejected", "expired", name="order_status"
    )
    position_side = postgresql.ENUM("long", "short", "flat", name="position_side")
    run_status = postgresql.ENUM("running", "stopped", "error", name="run_status")

    for enum in [
        market_type, asset_type, account_type,
        order_side, order_type_enum, order_status,
        position_side, run_status,
    ]:
        enum.create(op.get_bind(), checkfirst=True)

    # ---------- exchanges ----------
    op.create_table(
        "exchanges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False, unique=True),
        sa.Column("market_type", sa.Enum("crypto", "stock", "fx", name="market_type"), nullable=False),
        sa.Column("is_sandbox", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
    )

    # ---------- assets ----------
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exchange_id", sa.Integer(), sa.ForeignKey("exchanges.id"), nullable=False),
        sa.Column("asset_type", sa.Enum("crypto_spot", "crypto_future", "stock", "fx", name="asset_type"), nullable=False),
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
        sa.Column("account_type", sa.Enum("spot", "future", "margin", "cash", name="account_type"), nullable=False),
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
        sa.Column("status", sa.Enum("running", "stopped", "error", name="run_status"), nullable=False, server_default="running"),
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
        sa.Column("side", sa.Enum("buy", "sell", name="order_side"), nullable=False),
        sa.Column("order_type", sa.Enum("market", "limit", "stop", "stop_limit", name="order_type"), nullable=False),
        sa.Column("status", sa.Enum("open", "closed", "canceled", "rejected", "expired", name="order_status"), nullable=False, server_default="open"),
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
        sa.Column("side", sa.Enum("long", "short", "flat", name="position_side"), nullable=False),
        sa.Column("amount", sa.Numeric(30, 8), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_entry_price", sa.Numeric(20, 8)),
        sa.Column("unrealized_pnl", sa.Numeric(20, 8)),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("account_id", "asset_id"),
    )


def downgrade() -> None:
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
        "run_status", "position_side", "order_status",
        "order_type", "order_side", "account_type",
        "asset_type", "market_type",
    ]:
        postgresql.ENUM(name=name).drop(op.get_bind(), checkfirst=True)
