# ニュース取得 & AIエージェント売買判断 設計方針

## 1. 現状の確認（決まっていること）

| 項目 | 内容 |
|---|---|
| DB | PostgreSQL（asyncpg + SQLAlchemy asyncio） |
| マイグレーション | Alembic |
| 価格データ | ccxt / ccxt.pro（WebSocket） |
| LLMインターフェース | `LLMClient` Protocol 定義済み（Claude / GPT / Gemini 対応） |
| 既存テーブル | exchanges, assets, ohlcv, accounts, balances, orders, trades, positions, strategies, strategy_runs |
| データフロー | WebSocket → Strategy.on_tick() → UseCase.execute() → OrderRepository |

**未決定事項（本ドキュメントで方針を定める）**

- ニュースデータの取得方法
- ニュースデータのDB保存スキーマ
- エージェントによる売買判断フロー

---

## 2. ニュース取得方法

### 2-1. Pythonライブラリで取得できるか？ → できる（推奨）

スクレイピングより先に、以下の**APIベースのアプローチ**を使うべき。
利用規約的にも安全で、取得頻度制限や重複排除も楽。

#### 汎用ニュースAPI

| ライブラリ / サービス | 特徴 | 無料枠 |
|---|---|---|
| `feedparser` | RSS/Atomフィード解析。CoinDeskやCoinTelegraphなど多数が提供。APIキー不要。 | 無制限（フィード公開分） |
| `newsapi-python` | [NewsAPI.org](https://newsapi.org/) のWrapper。キーワード検索可能。 | 100件/日（無料プラン） |
| `gnews` | Google Newsのラッパー。日本語記事も取得可。 | 100件/日（無料プラン） |

#### 仮想通貨特化API

| サービス | 特徴 | 無料枠 |
|---|---|---|
| [CryptoPanic API](https://cryptopanic.com/developers/api/) | 仮想通貨ニュース専門。BTC/ETHなど銘柄フィルタ可能。センチメント付き。 | 50件/リクエスト（無料） |
| [Lunarcrush API](https://lunarcrush.com/developers/api/endpoints) | SNSエンゲージメント＋ニュース。感情分析スコア付き。 | 有料（$0~/月） |
| [Santiment API](https://santiment.net/) | オンチェーン＋ニュース。精度高いが有料寄り。 | 限定無料 |

**推奨構成**:
- まずは `feedparser`（コスト0、RSS対応サイト多数）+ `CryptoPanic API`（crypto特化）
- 必要に応じて NewsAPI.org を追加

### 2-2. Webスクレイピングが必要なケース

RSS/APIで取れないサイト（コインチェックブログ、国内取引所の公式お知らせ等）は、
スクレイピングで補完する。

| ライブラリ | 用途 |
|---|---|
| `httpx` + `beautifulsoup4` | 静的HTML取得・解析（現行スタックのasync friendlyなhttpxが望ましい） |
| `playwright` | JavaScriptレンダリングが必要なページ（SPAなど） |

> **注意**: スクレイピング対象サイトの利用規約を必ず確認すること。
> `robots.txt` に従い、過度なリクエストは避ける（1〜5分に1リクエスト程度）。

### 2-3. 定期実行の方法

| 方式 | ライブラリ | 特徴 |
|---|---|---|
| 軽量スケジューラ | `APScheduler` | 単一プロセス内で完結。cronライクな設定。 |
| 非同期ループ | `asyncio.sleep` | 既存のasyncコードと親和性高い。シンプル。 |
| タスクキュー | `Celery` + Redis | 本番・分散向け。オーバーエンジニアリングになりやすい。 |

**推奨**: まずは `asyncio` ループで実装し、スケールが必要になったら `APScheduler` or `Celery` に移行。

---

## 3. ニュースデータのDBスキーマ

### 3-1. 追加テーブル

```sql
-- ニュースソースマスタ
CREATE TABLE news_sources (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,  -- "CoinDesk", "CryptoPanic" など
    source_type VARCHAR(20) NOT NULL,           -- "rss" | "api" | "scraping"
    url         TEXT NOT NULL,
    is_active   BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- ニュース記事
CREATE TABLE news_articles (
    id              BIGSERIAL PRIMARY KEY,
    source_id       INTEGER REFERENCES news_sources(id) NOT NULL,
    external_id     VARCHAR(255),               -- 取得元固有ID（重複排除用）
    title           TEXT NOT NULL,
    summary         TEXT,                       -- 本文要約 or リード文
    url             TEXT NOT NULL,
    published_at    TIMESTAMPTZ,                -- 記事の公開日時
    fetched_at      TIMESTAMPTZ DEFAULT now(),  -- 取得日時
    raw_sentiment   VARCHAR(20),                -- ソース側のセンチメント（"bullish"/"bearish"など）
    UNIQUE (source_id, external_id)
);
CREATE INDEX idx_news_articles_published ON news_articles (published_at DESC);

-- ニュース記事 ↔ 銘柄の関連（多対多）
CREATE TABLE news_article_assets (
    article_id  BIGINT REFERENCES news_articles(id) ON DELETE CASCADE,
    asset_id    INTEGER REFERENCES assets(id),
    PRIMARY KEY (article_id, asset_id)
);

-- LLMによる分析結果
CREATE TABLE news_analysis (
    id              BIGSERIAL PRIMARY KEY,
    article_id      BIGINT REFERENCES news_articles(id) NOT NULL,
    strategy_run_id BIGINT REFERENCES strategy_runs(id),
    llm_model       VARCHAR(60) NOT NULL,        -- 使用したモデル名
    sentiment       VARCHAR(20) NOT NULL,         -- "bullish" | "bearish" | "neutral"
    confidence      NUMERIC(5,4),                -- 0.0〜1.0
    reasoning       TEXT,                         -- LLMの推論テキスト
    analyzed_at     TIMESTAMPTZ DEFAULT now()
);
```

### 3-2. 更新後のER図概要

```
news_sources ||--o{ news_articles       : "provides"
news_articles }o--o{ assets             : "news_article_assets"
news_articles ||--o{ news_analysis      : "analyzed as"
news_analysis }o--|| strategy_runs      : "informs"
```

---

## 4. エージェントによる売買判断フロー

### 4-1. 全体アーキテクチャ

```
[ニュース取得スケジューラ]
    │  feedparser / CryptoPanic API / scraping
    ▼
news_articles テーブルに保存
    │
    ▼
[NewsAnalysisUseCase]
    │  LLMClient.completion() を呼び出し
    │  プロンプト = ニュース本文 + 直近OHLCVサマリ
    ▼
news_analysis テーブルに保存
    │  sentiment / confidence / reasoning
    ▼
[Strategy.on_tick()]
    │  OHLCVシグナル × ニュースセンチメントを統合
    │  例: テクニカルBUYシグナル AND sentiment=bullish AND confidence>0.7 → 発注
    ▼
[UseCase.execute() → OrderRepository.place()]
    │
    ▼
orders → trades → positions/balances
```

### 4-2. LLMへのプロンプト設計方針

```
[system_prompt]
あなたは仮想通貨トレーダーです。
与えられたニュースとOHLCVデータから、BTC/USDTの短期（数時間〜1日）の
価格動向を判断し、JSON形式で回答してください。

[user_prompt]
## ニュース（過去1時間以内）
- {title}: {summary}
- ...

## 直近24時間のOHLCV（1h足）
{ohlcv_summary}

## 出力形式（Pydantic）
class TradingSignal(BaseModel):
    sentiment: Literal["bullish", "bearish", "neutral"]
    confidence: float  # 0.0〜1.0
    reasoning: str     # 判断根拠（日本語可）
```

既存の `LLMClient.completion()` に `response_format=TradingSignal` を渡すだけで構造化出力を得られる（既存インターフェースと完全に互換）。

### 4-3. 実装ディレクトリ構成（案）

```
src/
├── domain/
│   ├── entity/
│   │   ├── news_article.py        # 新規
│   │   └── news_analysis.py       # 新規
│   ├── ports/
│   │   ├── llm/client.py          # 既存（変更不要）
│   │   └── news/fetcher.py        # 新規: NewsFetcher Protocol
│   └── value_objects/
│       └── trading_signal.py      # 新規: TradingSignal Pydanticモデル
├── infra/
│   ├── database/
│   │   ├── news_article.py        # 新規: SQLAlchemy Model
│   │   └── news_analysis.py       # 新規: SQLAlchemy Model
│   └── news/
│       ├── rss_fetcher.py         # 新規: feedparserベース
│       └── cryptopanic_fetcher.py # 新規: CryptoPanic API
└── usecase/
    ├── fetch_news.py              # 新規: ニュース取得・保存ユースケース
    └── analyze_news.py            # 新規: LLM分析ユースケース
```

---

## 5. 次のアクション（優先順）

1. **依存ライブラリの追加**
   ```
   feedparser          # RSS取得
   httpx               # HTTP（scraping/API共通）
   beautifulsoup4      # HTML解析
   apscheduler         # 定期実行（必要に応じて）
   ```

2. **DBマイグレーション**: `news_sources`, `news_articles`, `news_article_assets`, `news_analysis` テーブルを追加

3. **NewsFetcher実装**: まず `feedparser` + CoinDesk RSS で動作確認

4. **NewsAnalysisUseCase実装**: 既存 `LLMClient` を使ってセンチメント分析

5. **Strategy統合**: 既存の `strategy_runs` フローにニュース分析結果を組み込む

---

## 6. 補足: ニュースソース候補

| ソース | 種別 | URL |
|---|---|---|
| CoinDesk | RSS | `https://www.coindesk.com/arc/outboundfeeds/rss/` |
| Cointelegraph | RSS | `https://cointelegraph.com/rss` |
| CryptoPanic | API | `https://cryptopanic.com/api/v1/posts/` |
| Bitcoin Magazine | RSS | `https://bitcoinmagazine.com/feed` |
| CoinPost（日本語） | RSS | `https://coinpost.jp/?feed=rss2` |
