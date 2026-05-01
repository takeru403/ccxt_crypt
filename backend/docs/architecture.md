# アーキテクチャ概要

## 設計方針: Domain-Driven Design (DDD)

このプロジェクトはクリーンアーキテクチャ（DDD）で設計されています。
核心的な考え方は「**ドメインロジックは外部依存を知らない**」です。

```
┌─────────────────────────────────────────────┐
│                  CLI Layer                  │  ← ユーザー入力の受け付け
│            (Typer コマンド群)               │
└──────────────────────┬──────────────────────┘
                       │ 呼び出す
┌──────────────────────▼──────────────────────┐
│              Use Case Layer                 │  ← アプリケーションロジック
│        (sync_ohlcv, fetch_news, ...)        │     何を・どの順でやるか
└──────────────────────┬──────────────────────┘
                       │ Port(Protocol)経由
┌──────────────────────▼──────────────────────┐
│              Domain Layer                   │  ← ビジネスルール
│   Entity / ValueObject / Strategy /         │     DBもAPIも知らない純粋計算
│   DomainService / Port(Interface)           │
└──────────────────────┬──────────────────────┘
                       │ 実装を注入
┌──────────────────────▼──────────────────────┐
│           Infrastructure Layer              │  ← 外部システムとの接続
│   Database(SQLAlchemy) / CCXT / Maxun /     │
│   Slack / Optimizer                         │
└─────────────────────────────────────────────┘
```

---

## レイヤー別の責務

### Domain Layer（ドメイン層）

ビジネスロジックの核心。外部ライブラリに依存しない。

```
backend/src/domain/
├── entity/          # ビジネスエンティティ（状態を持つオブジェクト）
│   ├── trading/     # Asset, OHLCV, Order, Position, Balance, LpplsState, LeadLagSignal
│   └── news/        # RawNews, NormalizedNews, NewsAnalysis, NewsPriceImpact, NewsSource
├── value_objects/   # 値オブジェクト（不変・型安全）
│   # Price, Quantity, Confidence, Symbol, Timeframe, SignalResult, ...
├── enums/           # 列挙型
│   # AssetType, OrderStatus, PositionSide, NewsDirection, EventType, ...
├── ports/           # インターフェース定義（Protocol）
│   ├── trading/     # OHLCVRepository, OrderRepository, ...
│   ├── news/        # RawNewsRepository, NewsFetcher, NewsFetcherFactory, ...
│   ├── strategy.py  # TradingStrategy Protocol
│   ├── optimizer.py # StrategyOptimizer Protocol
│   ├── llm/         # LLMClient Protocol
│   └── notification/# NotificationClient Protocol
├── services/        # ドメインサービス（複数エンティティにまたがる計算）
│   # LpplsService, LeadLagService, NewsAnalysisPromptService, RiskService
├── strategies/      # 戦略の具体実装
│   # LpplsStrategy, LeadLagStrategy, CompositeStrategy
└── exceptions.py    # ドメイン例外
```

### Infrastructure Layer（インフラ層）

外部システムとの接続。Portインターフェースを実装する。

```
backend/src/infra/
├── database/        # PostgreSQL + SQLAlchemy ORM
│   ├── trading/     # ORM Model + RepositoryImpl（取引関連）
│   └── news/        # ORM Model + RepositoryImpl（ニュース関連）
├── crypt/           # CCXT ラッパー（取引所API）
│   ├── ccxt_client.py
│   ├── exchange_order_parser.py
│   └── exchange_position_parser.py
├── rss/             # RSS フェッチャー実装
├── maxun/           # Maxun REST API クライアント + フェッチャー
├── news/            # NewsFetcherFactory 実装
├── slack/           # Slack Webhook 通知クライアント
└── optimizer/       # パラメータ最適化エンジン
    # GridSearch, RandomSearch, Optuna
```

### Use Case Layer（ユースケース層）

「何をどの順でやるか」を定義するアプリケーションサービス。
DBを読み書きし、ドメインサービス・戦略を呼び出す。

```
backend/src/usecase/
├── trading/
│   ├── sync_ohlcv.py        # OHLCV差分取得・保存
│   ├── sync_balance.py      # 残高同期
│   ├── sync_positions.py    # ポジション同期
│   ├── place_order.py       # 注文発行
│   ├── poll_order.py        # 注文状態確認
│   ├── cancel_order.py      # 注文キャンセル
│   ├── run_strategy.py      # 戦略実行（シグナル計算）
│   ├── run_backtest.py      # バックテスト実行
│   ├── live_trade.py        # ライブトレーディングループ
│   ├── optimize_strategy.py # パラメータ最適化
│   └── strategy_registry.py # 戦略レジストリ
└── news/
    ├── fetch_news.py          # ニュース取得・3層保存
    ├── analyze_news.py        # LLM分析（未実装）
    ├── sync_news.py           # スクレイパー設定をスキャンして一括取得
    ├── register_scraper.py    # スクレイパー設定登録
    └── measure_price_impact.py# ニュース後価格インパクト測定
```

### CLI Layer（CLIレイヤー）

```
backend/src/cli/
├── commands.py   # Typer アプリのルート定義
├── trading.py    # 取引コマンド群
└── news.py       # ニュースコマンド群
```

---

## 設計パターン

### Repository Pattern（リポジトリパターン）

**ドメイン層はPortインターフェース（Protocol）を定義するだけ**。
インフラ層がそれを実装する。

```python
# domain/ports/trading/repository.py（インターフェース定義）
class OHLCVRepository(Protocol):
    async def bulk_save(self, candles: list[OHLCVEntity]) -> None: ...
    async def find_latest_ts(self, asset_id: int, timeframe: str) -> datetime | None: ...

# infra/database/trading/repositories.py（実装）
class OHLCVRepositoryImpl(OHLCVRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def bulk_save(self, candles: list[OHLCVEntity]) -> None:
        models = [_to_model(c) for c in candles]
        self._session.add_all(models)
```

### Strategy Pattern（戦略パターン）

戦略は `TradingStrategy` Protocolを実装する。`StrategyRegistry` に登録することでCLIから名前で指定できる。

```python
class TradingStrategy(Protocol):
    def validate(self, context: StrategyContext) -> None: ...
    def compute(self, context: StrategyContext) -> SignalResult: ...

# StrategyRegistry に登録済みの戦略
registry = StrategyRegistry.build_default()
# "lppls", "lead_lag", "lppls_filtered_lead_lag", "ensemble"
```

### Value Object Pattern（値オブジェクトパターン）

すべての値オブジェクトは `frozen=True` で不変。
`Price` と `Quantity` は型が違うため混同によるバグを防ぐ。

```python
@dataclass(frozen=True)
class Price:
    value: Decimal

    def __post_init__(self):
        if self.value < 0:
            raise ValueError("Price must be non-negative")
```

### Factory Pattern（ファクトリパターン）

ニュースフェッチャーは `FetchMethod`（RSS / MAXUN）によって切り替わる。

```python
class NewsFetcherFactoryImpl(NewsFetcherFactory):
    def create(self, config: ScraperConfigEntity) -> NewsFetcher:
        if config.fetch_method == FetchMethod.RSS:
            return RSSNewsFetcher(config)
        elif config.fetch_method == FetchMethod.MAXUN:
            return MaxunNewsFetcher(self._maxun_client, config)
```

---

## データベーススキーマ構成

### 取引関連テーブル

```
exchanges ──┬── assets ──┬── ohlcv
            │            ├── lppls_states
            │            └── lead_lag_signals
            │
accounts ───┬── balances
            ├── orders ── trades
            └── positions

sector_definitions
strategies ── strategy_runs
```

### ニュース関連テーブル（3層構造）

```
news_sources ── scraper_configs
                    │
                    ▼
raw_news ──── normalized_news ──── news_analysis ──── news_price_impact
(Layer 1)        (Layer 2)           (Layer 3)
生データ保持     重複排除済み        LLM分析結果        予測精度検証
```

3層に分けている理由:
- **Layer 1 (raw_news)**: 生データを捨てない。プロンプト変更時に再分析できる
- **Layer 2 (normalized_news)**: content_hash で重複排除。event_key で同一事件をグルーピング
- **Layer 3 (news_analysis)**: 戦略が参照するのはここだけ。LLMの遅延・失敗が発注系に波及しない

---

## 非同期アーキテクチャ

全処理が `asyncio` + `SQLAlchemy async` で動作。

```python
# セッション管理パターン
async with AsyncSessionFactory() as session:
    ohlcv_repo = OHLCVRepositoryImpl(session)
    await ohlcv_repo.bulk_save(candles)
    await session.commit()

# 取引所クライアント
async with CcxtClient(config) as client:
    candles = await client.fetch_ohlcv(...)

# Slack通知
async with SlackNotifier(config) as notifier:
    await notifier.send_message("発注完了")
```

---

## 新しい戦略を追加する手順

1. `backend/src/domain/strategies/` に新クラスを作成し `TradingStrategy` を実装
2. `backend/src/usecase/trading/strategy_registry.py` の `build_default()` に登録
3. それだけでCLIから `--strategy 新戦略名` で実行できる

```python
# strategy_registry.py
def build_default() -> "StrategyRegistry":
    return StrategyRegistry({
        "lppls": LpplsStrategy(),
        "lead_lag": LeadLagStrategy(),
        "my_new_strategy": MyNewStrategy(),  # ← 追加するだけ
    })
```

---

## 新しいニュースソースを追加する手順

1. `register-scraper` CLIコマンドでソース情報とスクレイパー設定をDBに登録
2. `sync-news` を実行するだけで自動的に取得される
3. `fetch_method=rss` → `RSSNewsFetcher`、`fetch_method=maxun` → `MaxunNewsFetcher` が使われる

コードを書かずにニュースソースを追加できる設計になっている。
