import os
from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from alembic import context

load_dotenv()

# alembic.ini のlogging設定を読み込む
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 全モデルをimportしてBase.metadataに登録する
import src.infra.database  # noqa: E402, F401
from src.infra.database.base import Base  # noqa: E402

target_metadata = Base.metadata

# Alembic は psycopg2 (同期) で接続する。
# asyncpg は DDL の checkfirst が正しく動作しないため使わない。
ASYNC_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/ccxt_crypt",
)
# asyncpg → psycopg2 に書き換え
SYNC_URL = ASYNC_URL.replace("postgresql+asyncpg://", "postgresql+psycopg2://")


def run_migrations_offline() -> None:
    """URL直指定でSQLを出力するだけのオフラインモード（DB不要）"""
    context.configure(
        url=SYNC_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """psycopg2 同期エンジンを使ったオンラインマイグレーション"""
    connectable = create_engine(SYNC_URL, poolclass=NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
