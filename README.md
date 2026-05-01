# ccxt_crypt — 暗号通貨自動取引ボット

**ccxt_crypt** は、マルチ取引所対応の暗号通貨自動取引ボットです。定量的な取引戦略（LPPLS バブル検出・Lead-Lag 分析）と AI ニュース分析パイプラインを統合し、Domain-Driven Design (DDD) で設計されています。

---

## 目次

- [特徴](#特徴)
- [アーキテクチャ](#アーキテクチャ)
- [技術スタック](#技術スタック)
- [ディレクトリ構成](#ディレクトリ構成)
- [セットアップ](#セットアップ)
- [CLI コマンド](#cli-コマンド)
- [取引戦略](#取引戦略)
- [ニュース分析パイプライン](#ニュース分析パイプライン)
- [データベーススキーマ](#データベーススキーマ)
- [開発](#開発)

---

## 特徴

- **マルチ取引所対応**: CCXT 経由で Bybit・GMO コイン等に対応
- **定量戦略**: LPPLS バブル検出、Lead-Lag (セクターローテーション) を実装
- **AI ニュース分析**: LLM によるニュースのセンチメント分析と価格インパクト測定
- **ニュース → 価格ループ**: LLM の予測精度を実際の価格変動で検証
- **フルスタック非同期**: asyncio + SQLAlchemy async で高スループット設計
- **DDD クリーンアーキテクチャ**: ドメインロジックをインフラから完全分離

---

## アーキテクチャ

```
┌──────────────────────────────────────────────────────────────┐
│  CLI Layer (Typer)                                           │
│  trading.py  |  news.py                                      │
└────────────────────────┬─────────────────────────────────────┘
                         │
┌────────────────────────▼─────────────────────────────────────┐
│  Use Case Layer                                              │
│  SyncOHLCV  SyncBalance  SyncNews  RunStrategy               │
│  RegisterScraper  MeasurePriceImpact                         │
└──────────┬───────────────────────┬───────────────────────────┘
           │                       │
┌──────────▼──────┐   ┌────────────▼─────────────────────────┐
│  Domain Layer   │   │  Infrastructure Layer                 │
│  Entities       │   │  Database (SQLAlchemy + PostgreSQL)   │
│  Value Objects  │   │  Exchange (CCXT)                      │
│  Ports (IF)     │   │  News Scraper (Maxun)                 │
│  Services       │   └──────────────────────────────────────┘
│  Strategies     │
└─────────────────┘
```

5 つの層で構成されます：

| 層 | ディレクトリ | 役割 |
|---|---|---|
| CLI | `src/cli/` | Typer による CLI インターフェース |
| Use Case | `src/usecase/` | アプリケーションロジックの統合 |
| Domain | `src/domain/` | 純粋なビジネスロジック（外部依存なし） |
| Infrastructure | `src/infra/` | DB・取引所・スクレイパーの具体実装 |
| Config | `src/config/` | 環境設定（Pydantic Settings） |

---

## 技術スタック

| カテゴリ | ライブラリ / ツール |
|---|---|
| 言語 | Python 3.13+ |
| CLI | Typer |
| 取引所 API | CCXT 4.5+ |
| ORM | SQLAlchemy 2.0 (async) |
| DB | PostgreSQL 16+ |
| マイグレーション | Alembic |
| バリデーション | Pydantic 2 |
| 数値計算 | NumPy 2 / SciPy |
| ニュース収集 | Maxun (REST API) |
| タスクランナー | Justfile |
| コンテナ | Docker Compose |
| Lint / Format | Ruff |

---

## ディレクトリ構成

```
ccxt_crypt/
├── backend/
│   ├── main.py                      # CLI エントリポイント
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── docker-compose.yml
│   ├── justfile
│   ├── alembic/
│   │   └── versions/                # マイグレーションスクリプト
│   ├── data/
│   │   └── insert_test_data.sql     # テスト用シードデータ
│   ├── docs/
│   │   ├── system_design.md
│   │   ├── er_diagram.md
│   │   └── paper/                   # 参照論文
│   └── src/
│       ├── cli/
│       │   ├── commands.py          # メイン CLI 定義
│       │   ├── trading.py           # 取引コマンド
│       │   └── news.py              # ニュースコマンド
│       ├── config/
│       │   └── app_config.py        # DB / Exchange / Maxun 設定
│       ├── domain/
│       │   ├── entity/              # ドメインエンティティ
│       │   ├── enums/               # 列挙型
│       │   ├── ports/               # リポジトリインターフェース
│       │   ├── services/            # LPPLS / Lead-Lag アルゴリズム
│       │   ├── strategies/          # 戦略の具体実装
│       │   ├── value_objects/       # 値オブジェクト
│       │   └── news_hash.py         # ニュース重複排除
│       ├── infra/
│       │   ├── database/            # SQLAlchemy モデル & リポジトリ
│       │   ├── crypt/               # CCXT ラッパー
│       │   └── maxun/               # Maxun スクレイパークライアント
│       └── usecase/
│           ├── sync_ohlcv.py
│           ├── sync_balance.py
│           ├── sync_positions.py
│           ├── sync_news.py
│           ├── register_scraper.py
│           ├── measure_price_impact.py
│           ├── run_strategy.py
│           └── trading/
```

---

## セットアップ

### 前提条件

- Python 3.13+
- Docker (PostgreSQL 用)
- [uv](https://docs.astral.sh/uv/) パッケージマネージャ
- 取引所 API キー（Bybit 等）
- Maxun サービス（ニュース収集を使う場合）

### 手順

```bash
# 1. リポジトリをクローン
git clone https://github.com/takeru403/ccxt_crypt.git
cd ccxt_crypt/backend

# 2. 依存関係のインストール
uv sync

# 3. 環境変数の設定
cp ../.env.example ../.env
# .env を編集して API キー・DB URL を設定

# 4. PostgreSQL を起動
docker compose up -d postgres
# または: just db-up

# 5. マイグレーション実行
uv run alembic upgrade head
# または: just db-migrate

# 6. テストデータを挿入（任意）
just db-seed

# 7. 動作確認
uv run python main.py trading show-ohlcv --asset-id 1 --timeframe 1h --limit 10
```

### 環境変数 (`.env`)

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ccxt_crypt

# 取引所 (Bybit 例)
BYBIT_API_KEY=your_api_key
BYBIT_SECRET=your_secret
SANDBOX=true

# Maxun スクレイパー (ニュース収集)
MAXUN_BASE_URL=http://localhost:8080
MAXUN_API_KEY=your_maxun_key
MAXUN_TIMEOUT_SECONDS=180
```

---

## CLI コマンド

### 取引系

```bash
# OHLCV（ローソク足）を取引所から取得・保存
uv run python main.py trading sync-ohlcv \
  --asset-id 1 --symbol BTC/USDT --timeframe 1h --limit 500

# 残高を同期
uv run python main.py trading sync-balance --account-id 1

# ポジションを同期
uv run python main.py trading sync-positions --account-id 2 --exchange-id 1

# 残高・OHLCV を表示
uv run python main.py trading show-balance --account-id 1
uv run python main.py trading show-ohlcv --asset-id 1 --timeframe 1h --limit 10
```

### ニュース系

```bash
# スクレイパーを登録
uv run python main.py news register-scraper \
  --source CoinDesk \
  --base-url https://coindesk.com \
  --url https://coindesk.com/markets \
  --category crypto_native \
  --credibility 0.9

# ニュースを収集・保存
uv run python main.py news sync-news [--source NAME] [--symbols BTC ETH]

# 価格インパクトを計測（LLM 予測 vs 実際の価格変動）
uv run python main.py news measure-impact --asset-id 1 --timeframe 1h --limit 100

# 登録済みスクレイパー・ニュース・分析結果を表示
uv run python main.py news show-scrapers
uv run python main.py news show-news --asset-id 1 --limit 10
uv run python main.py news show-analysis --asset-id 1 --limit 10
```

### Justfile ショートカット

```bash
just db-up            # PostgreSQL 起動
just db-reset         # DB をリセット（Drop → Create → Migrate → Seed）
just db-migrate       # マイグレーション実行
just db-seed          # テストデータ挿入
just sync-ohlcv 1 'BTC/USDT' 1h 500
just show-ohlcv 1 1h 10
just lint             # Ruff でリント
just fmt              # Ruff でフォーマット
just check            # リント + フォーマットチェック
```

---

## 取引戦略

### 1. LPPLS（対数周期的べき乗則特異点）

投機的バブルの崩壊を事前検出する戦略です。

- 価格時系列を LPPLS モデルにフィッティング
- `bubble_confidence`（0.0〜1.0）を出力
- **ロングシグナル**: confidence < 0.3（割安）
- **ショートシグナル**: confidence > 0.7（過熱）
- フィットパラメータ（臨界時刻 tc、振動周波数 ω、位相 φ）を保存

### 2. Lead-Lag（セクターローテーション）

米国・日本の市場間の先行・遅行関係を利用する戦略です。

- **Partial Space PCA with Regularization** を実装（研究論文ベース）
- 入力: 米国セクターリターン + 日本セクターリターン（ローリングウィンドウ）
- 出力: 先行セクター（Leaders）と遅行セクター（Laggers）
- ロング/ショートペアを生成

### 3. Composite

LPPLS + Lead-Lag + ニュースシグナルを組み合わせた複合戦略です。

---

## ニュース分析パイプライン

ニュースを 3 段階で処理し、LLM 予測の精度を価格データで検証します。

```
Layer 1 (Raw)       Layer 2 (Normalized)     Layer 3 (Analysis)
RSS / API   ──→     重複排除                  LLM 分析
Playwright  ──→     コンテンツハッシュ        direction / confidence
Maxun       ──→     標準化フォーマット        novelty / event_type
                            │
                            ▼
                    Price Impact Measurement
                    ニュース後 1h / 4h / 24h の価格変動
                    LLM 予測 vs 実際の価格変動を記録
```

**LLM 分析の出力フィールド:**

| フィールド | 内容 |
|---|---|
| `direction` | bullish / bearish / neutral |
| `confidence` | 0.0〜1.0 |
| `novelty` | low / normal / high |
| `event_type` | regulation / hack_exploit / etf_approval / partnership / upgrade_fork / market_general / none |

---

## データベーススキーマ

主要テーブルの概要：

| テーブル | 役割 |
|---|---|
| `exchanges` | 取引所マスタ |
| `assets` | 銘柄マスタ（ティックサイズ等） |
| `ohlcv` | ローソク足データ |
| `accounts` | 取引口座 |
| `balances` | 残高スナップショット |
| `orders` | 注文ライフサイクル |
| `trades` | 約定履歴 |
| `positions` | 保有ポジション |
| `strategies` | 戦略定義 |
| `strategy_runs` | 戦略実行ログ |
| `lppls_states` | LPPLS モデル出力 |
| `raw_news` | 生ニュースデータ |
| `normalized_news` | 正規化済みニュース |
| `news_analysis` | LLM 分析結果 |
| `news_sources` | ニュースソースメタデータ |
| `news_price_impact` | ニュース後の価格変動記録 |

詳細は `backend/docs/er_diagram.md` を参照してください。

---

## 開発

```bash
# コード品質チェック
just lint    # Ruff でリント
just fmt     # Ruff でフォーマット
just check   # 両方実行

# テスト
uv run pytest

# マイグレーション作成
uv run alembic revision --autogenerate -m "description"
uv run alembic upgrade head
```

### デザインパターン

本プロジェクトでは以下のパターンを採用しています：

- **Repository Pattern**: ポート経由でデータアクセスを抽象化
- **Strategy Pattern**: 取引戦略をプラグイン形式で交換可能
- **Value Object Pattern**: 不変で型安全なドメイン値（`Price`, `Confidence` 等）
- **Use Case / Interactor Pattern**: 依存性注入によるユースケース実装
- **Adapter Pattern**: CCXT / Maxun クライアントが外部サービスをラップ
