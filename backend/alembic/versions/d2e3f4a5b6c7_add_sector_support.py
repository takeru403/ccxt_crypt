"""add_sector_support

Revision ID: d2e3f4a5b6c7
Revises: b5010162a490
Create Date: 2026-04-23 00:00:00.000000

変更内容:
  - sector_definitions テーブルを新規追加
  - assets テーブルに sector_id / country_code / currency_code カラムを追加
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: str | Sequence[str] | None = "b5010162a490"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---------- sector_definitions ----------
    op.create_table(
        "sector_definitions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "classification",
            sa.String(20),
            nullable=False,
            comment="分類体系名 (例: TOPIX17, GICS11)",
        ),
        sa.Column(
            "sector_code",
            sa.String(20),
            nullable=False,
            comment="分類体系内のセクターコード (例: 1617, XLB)",
        ),
        sa.Column("sector_name_ja", sa.Text(), comment="セクター名（日本語）"),
        sa.Column("sector_name_en", sa.Text(), comment="セクター名（英語）"),
        sa.Column(
            "is_cyclical",
            sa.Boolean(),
            comment="True=シクリカル / False=ディフェンシブ / NULL=未分類",
        ),
        sa.UniqueConstraint("classification", "sector_code", name="uq_sector_classification_code"),
    )

    # ---------- assets: 3カラム追加 ----------
    op.add_column(
        "assets",
        sa.Column(
            "sector_id",
            sa.Integer(),
            sa.ForeignKey("sector_definitions.id"),
            nullable=True,
            comment="所属セクター (TOPIX17/GICS11 など)",
        ),
    )
    op.add_column(
        "assets",
        sa.Column(
            "country_code",
            sa.String(2),
            nullable=True,
            comment="上場国コード (JP, US など)",
        ),
    )
    op.add_column(
        "assets",
        sa.Column(
            "currency_code",
            sa.String(3),
            nullable=True,
            comment="取引通貨コード (JPY, USD など)",
        ),
    )

    # ---------- 初期データ: TOPIX-17 ----------
    topix17_sectors = [
        # (sector_code, sector_name_ja, sector_name_en, is_cyclical)
        ("1617", "食品", "Foods", False),
        ("1618", "エネルギー資源", "Energy Resources", True),
        ("1619", "建設・資材", "Construction & Materials", None),
        ("1620", "素材・化学", "Materials & Chemicals", None),
        ("1621", "医薬品", "Pharmaceuticals", False),
        ("1622", "自動車・輸送機", "Automobiles & Transportation", None),
        ("1623", "鉄鋼・非鉄", "Steel & Nonferrous Metals", None),
        ("1624", "機械", "Machinery", None),
        ("1625", "電機・精密", "Electric Appliances & Precision", True),
        ("1626", "情報通信・サービスその他", "IT & Services", None),
        ("1627", "電力・ガス", "Electric Power & Gas", False),
        ("1628", "運輸・物流", "Transportation & Logistics", None),
        ("1629", "商社・卸売", "Trading & Wholesale", True),
        ("1630", "小売", "Retail Trade", False),
        ("1631", "銀行", "Banks", True),
        ("1632", "金融（除く銀行）", "Financials excl. Banks", None),
        ("1633", "不動産", "Real Estate", None),
    ]
    for code, name_ja, name_en, is_cyclical in topix17_sectors:
        op.execute(
            sa.text(
                "INSERT INTO sector_definitions (classification, sector_code, sector_name_ja, sector_name_en, is_cyclical) "
                f"VALUES ('TOPIX17', '{code}', '{name_ja}', '{name_en}', "
                + ("NULL" if is_cyclical is None else str(is_cyclical).upper())
                + ")"
            )
        )

    # ---------- 初期データ: GICS-11 (S&P500 SPDR ETF) ----------
    gics11_sectors = [
        # (sector_code, sector_name_ja, sector_name_en, is_cyclical)
        ("XLB", "素材", "Materials", True),
        ("XLC", "通信サービス", "Communication Services", None),
        ("XLE", "エネルギー", "Energy", True),
        ("XLF", "金融", "Financials", True),
        ("XLI", "資本財", "Industrials", None),
        ("XLK", "情報技術", "Information Technology", False),
        ("XLP", "生活必需品", "Consumer Staples", False),
        ("XLRE", "不動産", "Real Estate", True),
        ("XLU", "公益", "Utilities", False),
        ("XLV", "ヘルスケア", "Health Care", False),
        ("XLY", "一般消費財", "Consumer Discretionary", None),
    ]
    for code, name_ja, name_en, is_cyclical in gics11_sectors:
        op.execute(
            sa.text(
                "INSERT INTO sector_definitions (classification, sector_code, sector_name_ja, sector_name_en, is_cyclical) "
                f"VALUES ('GICS11', '{code}', '{name_ja}', '{name_en}', "
                + ("NULL" if is_cyclical is None else str(is_cyclical).upper())
                + ")"
            )
        )


def downgrade() -> None:
    op.drop_column("assets", "currency_code")
    op.drop_column("assets", "country_code")
    op.drop_column("assets", "sector_id")
    op.drop_table("sector_definitions")
