# CLI コマンドリファレンス

## 実行方法

```bash
# uv経由で実行
uv run ccxt-crypt <group> <command> [options]

# または Justfile のショートカットを使う
just <task>
```

---

## 取引コマンド (`trading`)

### アセット管理

#### `setup-asset` — アセット登録・初期化

```bash
uv run ccxt-crypt trading setup-asset <exchange> <symbol> <asset_type>
```

取引所からシンボル情報（tick_size, lot_size等）を取得してDBに登録します。

```bash
# 例
uv run ccxt-crypt trading setup-asset bybit "BTC/USDT" crypto_spot
uv run ccxt-crypt trading setup-asset bybit "BTC/USDT:USDT" crypto_future
```

`asset_type` の値:
- `crypto_spot` — 現物
- `crypto_future` — 先物
- `stock` — 株式
- `fx` — FX

---

### OHLCVデータ管理

#### `sync-ohlcv` — OHLCV 差分取得

```bash
uv run ccxt-crypt trading sync-ohlcv <asset_id> <symbol> <timeframe> <limit>
```

DBの最新タイムスタンプから現在までの差分を取得してUPSERTします。

```bash
# BTC/USDT の1時間足を最大500本取得
uv run ccxt-crypt trading sync-ohlcv 1 "BTC/USDT" 1h 500
```

#### `sync-ohlcv-range` — ヒストリカルデータ全件取得

```bash
uv run ccxt-crypt trading sync-ohlcv-range <asset_id> <symbol> <timeframe> <start> <end>
```

指定期間のOHLCVをページネーション付きで全件取得します。

```bash
# 2024年の全データを取得
uv run ccxt-crypt trading sync-ohlcv-range 1 "BTC/USDT" 1h 2024-01-01 2024-12-31
```

#### `show-ohlcv` — OHLCV 表示

```bash
uv run ccxt-crypt trading show-ohlcv <asset_id> <timeframe> [--limit 50]
```

---

### 残高・ポジション管理

#### `sync-balance` — 残高同期

```bash
uv run ccxt-crypt trading sync-balance <account_id>
```

取引所から現在残高を取得してスナップショットとして保存します。

#### `show-balance` — 残高表示

```bash
uv run ccxt-crypt trading show-balance <account_id>
```

#### `sync-positions` — ポジション同期

```bash
uv run ccxt-crypt trading sync-positions <account_id> <exchange_id>
```

---

### 注文管理

#### `place-order` — 注文発行

```bash
uv run ccxt-crypt trading place-order \
  --account-id 1 \
  --asset-id 1 \
  --symbol "BTC/USDT" \
  --side buy \
  --amount 0.001 \
  [--price 50000]  # 省略するとMARKET注文
```

#### `poll-order` — 注文状態確認

```bash
uv run ccxt-crypt trading poll-order <exchange_order_id> <symbol>
```

#### `cancel-order` — 注文キャンセル

```bash
uv run ccxt-crypt trading cancel-order <exchange_order_id> <symbol>
```

#### `show-orders` — 未約定注文表示

```bash
uv run ccxt-crypt trading show-orders <account_id>
```

---

### バックテスト・最適化

#### `backtest` — バックテスト実行

```bash
uv run ccxt-crypt trading backtest \
  <asset_id> <strategy> <timeframe> <start_date> <end_date> \
  [--params '{"window_days": 60}']
```

ウォークフォワード方式でバックテストを実行し、パフォーマンス指標を表示します。

```bash
# 例: 2024年のLPPLS戦略バックテスト
uv run ccxt-crypt trading backtest 1 lppls 1h 2024-01-01 2024-12-31
```

#### `optimize` — パラメータ最適化

```bash
uv run ccxt-crypt trading optimize \
  --asset-id 1 \
  --strategy lppls \
  --params '{"window_days": [30, 60, 120], "short_threshold": [0.6, 0.7, 0.8]}' \
  --optimizer optuna \
  --n-trials 50
```

`--optimizer` の値:
- `grid` — グリッドサーチ（全組み合わせ）
- `random` — ランダムサーチ
- `optuna` — ベイズ最適化（推奨）

---

### ライブトレード

#### `live-trade` — ライブトレーディング開始

```bash
uv run ccxt-crypt trading live-trade \
  --account-id 1 \
  --asset-id 1 \
  --symbol "BTC/USDT" \
  --strategy lppls \
  [--interval 300]  # シグナル計算間隔（秒）
```

Ctrl+C で停止。未約定注文はシャットダウン時に自動キャンセルされます。

---

## ニュースコマンド (`news`)

### スクレイパー管理

#### `register-scraper` — スクレイパー設定登録

```bash
uv run ccxt-crypt news register-scraper \
  <source_name> \
  <base_url> \
  <feed_url> \
  --fetch-method <rss|maxun> \
  [--robot-id <maxun_robot_id>]   # maxunの場合
```

```bash
# RSSソースを登録
uv run ccxt-crypt news register-scraper \
  "CoinTelegraph" \
  "https://cointelegraph.com" \
  "https://cointelegraph.com/rss" \
  --fetch-method rss

# Maxunロボットを登録
uv run ccxt-crypt news register-scraper \
  "CoinDesk" \
  "https://www.coindesk.com" \
  "https://www.coindesk.com/news" \
  --fetch-method maxun \
  --robot-id "abc123-robot-id"
```

#### `show-scrapers` — スクレイパー一覧表示

```bash
uv run ccxt-crypt news show-scrapers
```

---

### ニュース取得・表示

#### `sync-news` — ニュース一括取得

```bash
uv run ccxt-crypt news sync-news \
  [--source "CoinTelegraph"]  # 省略すると全アクティブスクレイパーを実行
  [--symbols "BTC,ETH"]       # 関連銘柄フィルタ（省略で全件）
```

`scraper_configs` テーブルの `is_active=true` な設定をすべてスキャンし、
`FetchMethod` に応じて `RSSNewsFetcher` または `MaxunNewsFetcher` を使って取得します。

#### `show-news` — ニュース表示

```bash
uv run ccxt-crypt news show-news <asset_id> [--limit 20]
```

---

### LLM分析

#### `analyze-news` — LLM分析実行

```bash
uv run ccxt-crypt news analyze-news <asset_id> \
  [--since-hours 24] \
  [--limit 50]
```

> **注意**: `LLMClient` の実装が未完成のため現在は `NotImplementedError` が発生します。

#### `show-analysis` — 分析結果表示

```bash
uv run ccxt-crypt news show-analysis <asset_id> [--limit 20]
```

---

### 価格インパクト測定

#### `measure-impact` — 価格インパクト測定

```bash
uv run ccxt-crypt news measure-impact <asset_id> <timeframe>
```

`news_price_impact` テーブルの未測定レコードに対して、
ニュース後1h/4h/24hの実際の価格変動を計測し、LLM予測との一致/不一致を記録します。

---

## Justfile ショートカット

```bash
just db-up           # PostgreSQL + Redis を Docker で起動
just db-down         # 停止
just db-migrate      # Alembic マイグレーション実行
just db-seed         # テストデータ投入

just sync-ohlcv 1 "BTC/USDT" 1h 500    # sync-ohlcv のショートカット
just backtest 1 lppls 1h 2024-01-01 2024-12-31

just lint            # Ruff lint
just fmt             # Ruff format
just check           # lint + format 両方
```

---

## 環境変数

`.env.example` をコピーして `.env` を作成してください。

```env
# データベース
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ccxt_crypt
DB_ECHO=false

# 取引所（Bybit）
BYBIT_API_KEY=your_api_key
BYBIT_SECRET=your_secret
SANDBOX=true                # true=テストネット、false=本番

# Maxun（オプション）
MAXUN_BASE_URL=http://localhost:8080
MAXUN_API_KEY=your_maxun_key
MAXUN_TIMEOUT_SECONDS=180

# Slack通知（オプション）
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
```

---

## よくあるワークフロー

### 初期セットアップ

```bash
# 1. .envを設定
cp .env.example .env && vim .env

# 2. DBを起動・マイグレーション
just db-up
just db-migrate

# 3. テストデータ投入（オプション）
just db-seed

# 4. アセット登録
uv run ccxt-crypt trading setup-asset bybit "BTC/USDT" crypto_spot

# 5. ヒストリカルデータ取得
uv run ccxt-crypt trading sync-ohlcv-range 1 "BTC/USDT" 1h 2023-01-01 2024-12-31
```

### バックテストサイクル

```bash
# バックテスト実行
uv run ccxt-crypt trading backtest 1 lppls 1h 2024-01-01 2024-12-31

# パラメータ最適化
uv run ccxt-crypt trading optimize \
  --asset-id 1 --strategy lppls \
  --params '{"window_days": [60, 120, 252]}' \
  --optimizer optuna --n-trials 30

# 最良パラメータで再バックテスト
uv run ccxt-crypt trading backtest 1 lppls 1h 2024-06-01 2024-12-31 \
  --params '{"window_days": 120}'
```

### ニュースパイプラインの稼働

```bash
# スクレイパー登録
uv run ccxt-crypt news register-scraper \
  "CoinTelegraph" "https://cointelegraph.com" "https://cointelegraph.com/rss" \
  --fetch-method rss

# 手動でニュースを取得
uv run ccxt-crypt news sync-news

# 結果を確認
uv run ccxt-crypt news show-news 1 --limit 10

# 価格インパクト測定（定期実行を推奨）
uv run ccxt-crypt news measure-impact 1 1h
```
