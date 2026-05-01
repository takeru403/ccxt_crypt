"""add_fetch_method_to_scraper_configs

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-04-27 00:00:00.000000

変更内容:
  - scraper_configs.fetch_method は e1f2a3b4c5d6 で既に定義済み（統合済み）
  - このマイグレーションは既存 DB への互換 upgrade 用: カラムが存在しない場合のみ追加
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f2a3b4c5d6e7"
down_revision: str | Sequence[str] | None = "e1f2a3b4c5d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # e1f2a3b4c5d6 で scraper_configs を新規作成する場合はカラムが既に含まれている。
    # e1f2a3b4c5d6 適用済みの DB に対しては何もしない（カラムは存在する）。
    bind = op.get_bind()
    result = bind.execute(
        sa.text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='scraper_configs' AND column_name='fetch_method'"
        )
    )
    if result.fetchone() is None:
        op.add_column(
            "scraper_configs",
            sa.Column(
                "fetch_method",
                sa.String(20),
                nullable=False,
                server_default="maxun",
            ),
        )


def downgrade() -> None:
    # fetch_method は e1f2a3b4c5d6 で管理するため、ここでは削除しない
    pass
