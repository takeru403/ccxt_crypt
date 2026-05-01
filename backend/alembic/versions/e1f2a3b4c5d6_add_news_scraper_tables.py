"""add_news_scraper_tables

Revision ID: e1f2a3b4c5d6
Revises: d2e3f4a5b6c7
Create Date: 2026-04-26 00:00:00.000000

変更内容:
  - news_sources テーブルを新規追加（ソース信頼性管理）
  - scraper_configs テーブルを新規追加（Maxun ロボット設定管理）
  - news_price_impact テーブルを新規追加（LLM 予測精度検証）
  - raw_news テーブルに source_id カラムを追加
  - source_category / impact_direction PostgreSQL ENUM を追加

注意:
  sa.Enum を op.create_table で使うと SQLAlchemy 2.0 では _on_table_create イベントが
  create_type=False を無視して型を自動作成しようとする (SQLAlchemy 2.0.49 の挙動)。
  そのため enum 型は raw SQL (DO ブロック) で作成し、
  カラム型定義には sa.String を使って PostgreSQL 側の型制約に任せる。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e1f2a3b4c5d6"
down_revision: str | Sequence[str] | None = "d2e3f4a5b6c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    # ---------- Enum types: raw SQL で作成 ----------
    # SQLAlchemy の sa.Enum を op.create_table で使うと _on_table_create が
    # create_type=False を無視するため、raw SQL のみで型を管理する。
    bind.execute(
        sa.text(
            "DO $$ BEGIN "
            "  CREATE TYPE source_category AS ENUM ('crypto_native', 'mainstream', 'social'); "
            "EXCEPTION WHEN duplicate_object THEN NULL; "
            "END $$;"
        )
    )
    bind.execute(
        sa.text(
            "DO $$ BEGIN "
            "  CREATE TYPE impact_direction AS ENUM ('up', 'down', 'flat'); "
            "EXCEPTION WHEN duplicate_object THEN NULL; "
            "END $$;"
        )
    )

    # ---------- news_sources ----------
    # category カラムは source_category 型を直接 SQL で指定する
    op.create_table(
        "news_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("credibility", sa.Numeric(3, 2), nullable=False, server_default=sa.text("0.5")),
        sa.Column("avg_impact_latency_sec", sa.Integer()),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    # カラム型を PostgreSQL native enum に変更する
    bind.execute(
        sa.text("ALTER TABLE news_sources ALTER COLUMN category TYPE source_category USING category::source_category")
    )

    # ---------- scraper_configs ----------
    op.create_table(
        "scraper_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("news_sources.id"), nullable=False),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("fetch_method", sa.String(20), nullable=False, server_default="maxun"),
        sa.Column("robot_id", sa.String(100)),
        sa.Column("target_url", sa.Text(), nullable=False),
        sa.Column("schedule", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("field_mapping", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_run_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("idx_scraper_configs_active", "scraper_configs", ["is_active"])

    # ---------- raw_news: source_id カラム追加 ----------
    op.add_column(
        "raw_news",
        sa.Column(
            "source_id",
            sa.Integer(),
            sa.ForeignKey("news_sources.id"),
            nullable=True,
        ),
    )

    # ---------- news_price_impact ----------
    op.create_table(
        "news_price_impact",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "news_analysis_id",
            sa.BigInteger(),
            sa.ForeignKey("news_analysis.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("price_at_news", sa.Numeric(20, 8), nullable=False),
        sa.Column("price_1h_after", sa.Numeric(20, 8)),
        sa.Column("price_4h_after", sa.Numeric(20, 8)),
        sa.Column("price_24h_after", sa.Numeric(20, 8)),
        sa.Column("actual_direction", sa.String(10)),
        sa.Column("prediction_correct", sa.Boolean()),
        sa.Column("measured_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    # actual_direction を impact_direction 型に変更する
    bind.execute(
        sa.text(
            "ALTER TABLE news_price_impact "
            "ALTER COLUMN actual_direction TYPE impact_direction "
            "USING actual_direction::impact_direction"
        )
    )
    op.create_index("idx_price_impact_asset_pending", "news_price_impact", ["asset_id", "price_24h_after"])
    op.create_index("idx_price_impact_measured_at", "news_price_impact", ["measured_at"])


def downgrade() -> None:
    op.drop_index("idx_price_impact_measured_at", table_name="news_price_impact")
    op.drop_index("idx_price_impact_asset_pending", table_name="news_price_impact")
    op.drop_table("news_price_impact")

    op.drop_column("raw_news", "source_id")

    op.drop_index("idx_scraper_configs_active", table_name="scraper_configs")
    op.drop_table("scraper_configs")
    op.drop_table("news_sources")

    bind = op.get_bind()
    bind.execute(sa.text("DROP TYPE IF EXISTS impact_direction"))
    bind.execute(sa.text("DROP TYPE IF EXISTS source_category"))
