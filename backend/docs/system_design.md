# システム設計ドキュメント v2

> 旧ドキュメント（news_agent_design.md / news_fetcher_design.md）を統合・改訂。
> レビュー指摘を受けて「リアルタイム性」「LPPLS組み込み」「ニュース保存設計」を再設計。

---

## 1. 実現可能性の確認

### 1-1. Python で全部作れるか？ → 作れる

| 懸念点 | 結論 |
|---|---|
| ccxt でリアルタイムデータを取れるか | ccxt.pro の WebSocket で取れる。ただし OHLCV は REST より約定ストリームから自前生成する方がよい |
| LPPLS を Python で動かせるか | `lppls` ライブラリが公開されており問題なし。ただし毎ティック計算は重いので設計に注意 |
| ニュース取得を Python で自動化できるか | feedparser / CryptoPanic API / Playwright すべて Python で動く |
| LLM をリアルタイム処理に組み込めるか | 同期パスに入れると詰まる。非同期ワーカーで分離する |

---

## 2. 全体アーキテクチャ

処理の特性が異なる6つのサービスに分割する。
これらは全て Python asyncio で動作し、サービス間は asyncio.Queue で疎結合にする。

```
┌─────────────────────────────────────────────────────────────────┐
│                      market_data_service                         │
│  ccxt.pro WebSocket                                              │
│  watch_trades() → 約定イベント → market_event_queue             │
│  ohlcv_aggregator → ローリング足生成 → ohlcv テーブル保存       │
└──────────────────────────────┬──────────────────────────────────┘
                               │ market_event_queue
┌──────────────────────────────▼──────────────────────────────────┐
│                       feature_service                            │
│  1分足確定ごとに LPPLS 再計算                                    │
│  bubble_confidence / tc_estimate / oscillation_phase を保存      │
│  → feature_store（PostgreSQL lppls_states テーブル）            │
└──────────────────────────────┬──────────────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │                   │                    │
┌─────────▼────────┐  ┌───────▼────────┐  ┌───────▼────────────┐
│ news_ingestion   │  │ signal_service │  │ execution_service  │
│ _service         │  │                │  │                    │
│ RSS/CryptoPanic  │  │ lppls_state    │  │ ccxt で発注        │
│ Playwright/Maxun │  │ + momentum     │  │ orders/trades 保存 │
│ → raw_news 保存  │  │ + news_state   │  │                    │
│ → analysis_queue │  │ → order_intent │  │                    │
└─────────┬────────┘  └───────┬────────┘  └────────────────────┘
          │                   │
┌─────────▼────────┐          │
│ news_analysis    │──────────┘
│ _worker          │  news_analysis テーブルを
│ LLM分析（非同期）│  signal_service が参照
│ → news_analysis  │
│   テーブル保存   │
└──────────────────┘
```

### 2-1. サービス間の責務境界

| サービス | 責務 | 処理頻度 |
|---|---|---|
| market_data_service | 約定取得・OHLCV生成・保存 | リアルタイム（ミリ秒〜秒） |
| feature_service | LPPLS再計算・特徴量保存 | 1〜5分ごと（足確定時） |
| news_ingestion_service | ニュース取得・正規化・生データ保存 | 15分〜1時間ごと |
| news_analysis_worker | LLM分析・news_analysis保存 | 非同期・キュー処理 |
| signal_service | LPPLS状態×ニュース状態→発注意図 | 足確定ごと or ティックごと |
| execution_service | 実際の発注・約定管理 | シグナル発火時 |

---

## 3. 市場データ取得設計

### 3-1. OHLCV は REST ではなく約定ストリームから自前生成する

**なぜ REST 取得では不十分か**

ccxt の REST `fetch_ohlcv()` は取引所が集計した二次加工データを返す。
配信遅延が数秒〜数十秒あり、リアルタイム性を要求する LPPLS 入力には不向き。

**推奨構成**

```python
# ccxt.pro の WebSocket で約定を受け取る
exchange = ccxtpro.bybit()
while True:
    trades = await exchange.watch_trades("BTC/USDT")
    for trade in trades:
        ohlcv_aggregator.on_trade(trade)  # 自前で1分足を組み立て
```

**代替**: `cryptofeed` ライブラリは複数取引所の WebSocket を統一インターフェースで扱える。
発注は ccxt/ccxt.pro、受信は cryptofeed、という分離も有効。

### 3-2. OHLCV 生成の実装イメージ

```python
class OHLCVAggregator:
    """約定ストリームからローリングでOHLCV足を組み立てる。"""

    def on_trade(self, trade: dict) -> OHLCVEntity | None:
        """
        約定を受け取り、足が確定したら OHLCVEntity を返す。
        足未確定なら None を返す。
        """
        ...

    def current_bar(self) -> OHLCVEntity:
        """現在進行中の未確定足を返す。"""
        ...
```

---

## 4. LPPLS 組み込み設計

### 4-1. LPPLS は「低頻度更新の特徴量」として扱う

**やってはいけないこと**

```
❌ 毎約定ごとに LPPLS を最適化する
   → 数値最適化（curve_fit）は 1回 数秒かかる。ストリームが詰まる。
```

**正しい位置づけ**

```
✅ 1分足（または5分足）が確定するたびに feature_service が再計算し、
   結果を lppls_states テーブルに保存する。
   signal_service は最新の lppls_states を「読むだけ」にする。
```

### 4-2. lppls_states テーブル

```sql
CREATE TABLE lppls_states (
    id              BIGSERIAL PRIMARY KEY,
    asset_id        INTEGER REFERENCES assets(id) NOT NULL,
    timeframe       VARCHAR(5) NOT NULL,        -- "1m", "5m" など
    computed_at     TIMESTAMPTZ NOT NULL,        -- 計算実行時刻
    window_start    TIMESTAMPTZ NOT NULL,        -- フィッティング窓の開始
    window_end      TIMESTAMPTZ NOT NULL,        -- フィッティング窓の終端

    -- LPPLS フィッティング結果
    bubble_confidence   NUMERIC(5,4),           -- バブル確信度 0.0〜1.0
    tc_estimate         TIMESTAMPTZ,             -- 推定臨界時刻
    oscillation_phase   NUMERIC(8,4),           -- 振動位相
    fit_residual        NUMERIC(12,8),          -- フィッティング残差（信頼性指標）

    -- フィッティングパラメータ（再現性のため保持）
    params              JSONB,                  -- {A, B, C, m, omega, phi}

    is_valid            BOOLEAN NOT NULL DEFAULT true  -- 最適化が収束したか
);
CREATE INDEX idx_lppls_asset_ts ON lppls_states (asset_id, computed_at DESC);
```

### 4-3. LPPLS × ニュース × モメンタムの統合シグナル

LPPLS はバブル継続か終焉かの判断に使い、「順張り継続」か「撤退警戒」かを切り分ける。

```
bubble_confidence が高い（>0.7）
  + 価格モメンタムが正（直近 N 足で上昇）
  + ニュースセンチメントが非悪化（score > -0.2）
  → 順張り継続（BUY or ホールド）

bubble_confidence が高い（>0.7）
  + tc_estimate が近い（あと X 時間以内）
  + ニュースが規制/Hack で急悪化（CRITICAL イベント）
  → 即時縮小・利確（SELL or ポジション縮小）
```

---

## 5. ニュース取得方法

### 5-1. 取得方法の選定

| 方法 | コスト | JS対応 | センチメント | 推奨優先度 |
|---|---|---|---|---|
| RSS + feedparser | 無料 | ✗ | なし | ★★★ まず使う |
| CryptoPanic API | 無料枠 | ✗ | あり（投票ベース） | ★★★ 同時導入 |
| Playwright | 無料 | ◎ | なし | ★★ RSS未対応サイト向け |
| Maxun（OSS） | 無料 | ◎ | なし | ★ 管理コストと相談 |

**Maxun の使い方**: Python ネイティブ SDK はなし。Docker でセルフホストし、httpx で REST API 呼び出し。
GUIでスクレイピング定義を管理できるため、サイト構造が変わっても Python コードを触らずに対応できる。

### 5-2. 主要ニュースソース

| ソース | 種別 | URL |
|---|---|---|
| CoinTelegraph | RSS | `https://cointelegraph.com/rss` |
| CoinDesk | RSS | `https://www.coindesk.com/arc/outboundfeeds/rss/` |
| Bitcoin Magazine | RSS | `https://bitcoinmagazine.com/feed` |
| CoinPost（日本語） | RSS | `https://coinpost.jp/?feed=rss2` |
| CryptoPanic | API | `https://cryptopanic.com/api/v2/posts/` |

---

## 6. ニュース保存設計（3層構造）

### 6-1. なぜ3層に分けるか

旧設計では「取得 → news_analysis」の2段階だったが、実運用上は**生データを捨てない**ことが重要。
プロンプト変更・別モデルでの再分析・誤分類検証のために生データが必要になる。

```
[Layer 1] raw_news          ← 生データをそのまま保存。再解析可能にする
              ↓ 正規化・重複排除
[Layer 2] normalized_news   ← canonical URL・content_hash で重複排除済み
              ↓ LLM分析（非同期ワーカー）
[Layer 3] news_analysis     ← 解釈結果のみ。戦略が参照するのはここ
```

### 6-2. DBスキーマ

#### Layer 1: raw_news（生データ）

```sql
CREATE TABLE raw_news (
    id              BIGSERIAL PRIMARY KEY,
    source_name     VARCHAR(100) NOT NULL,      -- "CoinTelegraph RSS", "CryptoPanic API" など
    fetch_method    VARCHAR(20) NOT NULL,        -- "rss" | "api" | "playwright" | "maxun"
    external_id     VARCHAR(255),               -- ソース固有ID
    raw_payload     JSONB NOT NULL,             -- 取得した生JSON/XMLをそのまま保存
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now()  -- システムが取得した時刻
);
-- 重複取得防止
CREATE UNIQUE INDEX idx_raw_news_source_ext ON raw_news (source_name, external_id)
    WHERE external_id IS NOT NULL;
```

**`ingested_at` を必ず保持する理由**: ニュース公開から何分後に自分が知れたかが戦略の優位性に直結する。
公開 15 分後に初取得したニュースで市場に先行することはできない。

#### Layer 2: normalized_news（正規化済みニュース）

```sql
CREATE TABLE normalized_news (
    id              BIGSERIAL PRIMARY KEY,
    raw_id          BIGINT REFERENCES raw_news(id) NOT NULL,
    source_name     VARCHAR(100) NOT NULL,
    fetch_method    VARCHAR(20) NOT NULL,

    -- 時刻（必ず両方保持）
    source_published_at  TIMESTAMPTZ,          -- 元記事の公開日時（ソース由来）
    ingested_at          TIMESTAMPTZ NOT NULL, -- システムが取得した時刻（raw_news から引き継ぎ）
    first_seen_at        TIMESTAMPTZ NOT NULL, -- 同一イベントを最初に観測した時刻（重複排除後）

    -- コンテンツ
    title           TEXT NOT NULL,
    summary         TEXT,
    canonical_url   TEXT NOT NULL,             -- トラッキングパラメータ除去後のURL
    content_hash    VARCHAR(64) NOT NULL,       -- SHA256(title + canonical_url) で重複検出
    language        CHAR(2) NOT NULL DEFAULT 'en',  -- ISO 639-1

    -- 分類
    content_type    VARCHAR(20) NOT NULL DEFAULT 'article',
                    -- "article" | "press_release" | "social" | "regulatory"
    market_scope    VARCHAR(20) NOT NULL DEFAULT 'single_asset',
                    -- "single_asset" | "exchange_specific" | "macro" | "regulation"
    importance_hint VARCHAR(10) NOT NULL DEFAULT 'normal',
                    -- "low" | "normal" | "high" | "critical"

    -- ソースが提供するメタ情報
    raw_sentiment   VARCHAR(20),               -- "bullish" | "bearish" | "important" (CryptoPanic 等)
    source_domain   VARCHAR(100),              -- "coindesk.com" 等

    -- イベント同一性
    event_key       VARCHAR(64),               -- 同一イベントをまとめるキー（複数ソースが同じ事件を報道）

    UNIQUE (content_hash)
);
CREATE INDEX idx_normalized_news_published ON normalized_news (source_published_at DESC);
CREATE INDEX idx_normalized_news_ingested  ON normalized_news (ingested_at DESC);

-- ニュース ↔ 銘柄の関連
CREATE TABLE normalized_news_assets (
    news_id     BIGINT REFERENCES normalized_news(id) ON DELETE CASCADE,
    asset_id    INTEGER REFERENCES assets(id),
    PRIMARY KEY (news_id, asset_id)
);
```

#### Layer 3: news_analysis（LLM分析結果）

```sql
CREATE TABLE news_analysis (
    id                  BIGSERIAL PRIMARY KEY,
    news_id             BIGINT REFERENCES normalized_news(id) NOT NULL,
    strategy_run_id     BIGINT REFERENCES strategy_runs(id),  -- 戦略外バッチなら NULL
    llm_model           VARCHAR(60) NOT NULL,

    -- 4軸分析（sentiment だけでなく novelty と scope も持つ）
    direction           VARCHAR(10) NOT NULL,    -- "bullish" | "bearish" | "neutral"
    confidence          NUMERIC(5,4) NOT NULL,   -- 0.0〜1.0
    novelty             VARCHAR(10) NOT NULL DEFAULT 'normal',
                        -- "low"（焼き直し記事）| "normal" | "high"（初報・新情報）
    market_scope        VARCHAR(20) NOT NULL,    -- Layer2 と同じ分類（LLMが再判定）
    event_type          VARCHAR(20) NOT NULL DEFAULT 'none',
                        -- "regulation" | "hack_exploit" | "etf_approval" |
                        -- "partnership" | "upgrade_fork" | "market_general" | "none"

    reasoning           TEXT NOT NULL,           -- LLM の推論テキスト（監査・デバッグ用）
    analyzed_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_news_analysis_news     ON news_analysis (news_id);
CREATE INDEX idx_news_analysis_analyzed ON news_analysis (analyzed_at DESC);
```

### 6-3. 時刻フィールドの使い分け

| フィールド | 意味 | 使いどころ |
|---|---|---|
| `source_published_at` | 元記事の公開時刻（ソースが言っている時刻） | ニュースの絶対的な鮮度判断 |
| `ingested_at` | システムが取得した時刻 | 「いつ自分が知れたか」＝優位性の判断 |
| `first_seen_at` | 重複排除後、最初に同一イベントを観測した時刻 | イベントの実質的な初報時刻 |

**鮮度の定義は `ingested_at` 基準**:
signal_service が「直近 N 分以内のニュース」を参照する際は `ingested_at` を使う。
`source_published_at` が古くても `ingested_at` が最近なら戦略はそのニュースをまだ知らないはず。

---

## 7. ニュース分析設計

### 7-1. LLM は同期パスに入れない

```
❌ 旧設計:
   Strategy.on_tick() → LLM呼び出し → TradingSignal → 発注判定
   （LLMのレイテンシがティック処理を止める）

✅ 新設計:
   [news_analysis_worker] が非同期でLLM分析を先行実行・保存
   [signal_service] は最新の news_analysis を「読むだけ」
   （LLMの遅延・失敗が発注系に波及しない）
```

### 7-2. LLM への入力設計

```
[system_prompt]
あなたは仮想通貨市場のアナリストです。
提示されたニュースを分析し、JSON形式で回答してください。

[user_prompt]
## ニュース記事
タイトル: {title}
サマリ: {summary}
ソース: {source_name}（{language}）
公開: {source_published_at} / 取得: {ingested_at}

## 参考：直近 1h 足 OHLCV（最新 24 本）
{ohlcv_summary}  ← LPPLS計算済みのbubble_confidenceも付与する

## 出力形式
direction: "bullish" | "bearish" | "neutral"
confidence: 0.0〜1.0
novelty: "low" | "normal" | "high"
  （low=他記事の焼き直し、high=初報・市場未織り込みの新情報）
market_scope: "single_asset" | "exchange_specific" | "macro" | "regulation"
event_type: "regulation" | "hack_exploit" | "etf_approval" |
            "partnership" | "upgrade_fork" | "market_general" | "none"
reasoning: 判断根拠（日本語可）
```

### 7-3. novelty が sentiment より先に効く場面

古いニュースの焼き直し記事（`novelty=low`）は市場に織り込み済みのため、
強い `direction=bullish` であっても価格への影響は小さい。

```python
def effective_signal_weight(analysis: NewsAnalysisEntity) -> float:
    novelty_multiplier = {"low": 0.2, "normal": 1.0, "high": 1.8}
    scope_multiplier = {
        "regulation": 1.5,   # マクロ影響大
        "macro": 1.3,
        "single_asset": 1.0,
        "exchange_specific": 0.7,  # 特定取引所の話は影響範囲が狭い
    }
    return (
        float(analysis.confidence)
        * novelty_multiplier[analysis.novelty]
        * scope_multiplier[analysis.market_scope]
    )
```

---

## 8. シグナル統合設計

### 8-1. 合成センチメントスコア

```python
def composite_news_score(
    analyses: list[NewsAnalysisEntity],
    window_hours: int = 6,
) -> float:
    """
    戻り値: -1.0（強いbearish）〜 +1.0（強いbullish）
    novelty・market_scope・時間減衰を加味した加重平均。
    """
    direction_map = {"bullish": 1.0, "neutral": 0.0, "bearish": -1.0}
    total_weight, weighted_sum = 0.0, 0.0

    for a in analyses:
        age_h = (datetime.now(UTC) - a.ingested_at).total_seconds() / 3600
        time_decay = max(0.0, 1.0 - age_h / window_hours)
        weight = effective_signal_weight(a) * time_decay
        weighted_sum += direction_map[a.direction] * weight
        total_weight += weight

    return weighted_sum / total_weight if total_weight > 0 else 0.0
```

### 8-2. LPPLS × ニュース × モメンタムの発注テーブル

| LPPLS状態 | ニューススコア | モメンタム | 判定 |
|---|---|---|---|
| bubble_confidence < 0.4 | any | 正 | 通常順張り（LPPLSは無視） |
| bubble_confidence 0.4〜0.7 | > +0.2 | 正 | 順張り継続 |
| bubble_confidence 0.4〜0.7 | < -0.2 | 正 | 見送り（ニュースが逆向き） |
| bubble_confidence > 0.7 | > +0.2 AND novelty=high | 正 | 乗り遅れ注意で小ロット継続 |
| bubble_confidence > 0.7 | < -0.3 OR event_type=hack/regulation | any | **即時縮小・撤退** |
| tc_estimate まで < 2h | any | any | **ポジション縮小開始** |

### 8-3. CRITICAL イベントの即時対応

```python
CRITICAL_EVENT_TYPES = {EventType.HACK_EXPLOIT, EventType.REGULATION}

async def on_news_analyzed(analysis: NewsAnalysisEntity) -> None:
    if (
        analysis.event_type in CRITICAL_EVENT_TYPES
        and analysis.confidence > 0.8
        and analysis.novelty in ("normal", "high")
    ):
        # 発注系サービスに緊急シグナルをキュー投入
        await critical_signal_queue.put(CriticalSignal(
            event_type=analysis.event_type,
            direction=analysis.direction,
            asset_symbols=analysis.asset_symbols,
        ))
```

---

## 9. 汎用 RawNewsItem スキーマ

取得方法（RSS / API / Playwright / Maxun）を差し替えても後続処理が変わらない唯一の出口。

```python
class RawNewsItem(BaseModel):
    """NewsFetcher.fetch() が返す生ニュースDTO。DBへの保存前の一時構造。"""

    # 識別
    source_name: str          # "CoinTelegraph RSS", "CryptoPanic API" 等
    fetch_method: FetchMethod # "rss" | "api" | "playwright" | "maxun"
    external_id: str | None   # ソース固有ID。None なら canonical_url をキーにする

    # コンテンツ
    title: str
    summary: str | None
    url: Url                  # 生URL（正規化前）
    source_published_at: datetime | None

    # メタ
    language: str = "en"                          # ISO 639-1
    content_type: ContentType = ContentType.ARTICLE
    market_scope: MarketScope = MarketScope.SINGLE_ASSET
    raw_sentiment: str | None = None              # ソース提供のセンチメント（CryptoPanic等）
    symbols: list[str] = []                       # 関連銘柄シンボル
    importance_hint: ImportanceLevel = ImportanceLevel.NORMAL

    # 生ペイロード（Layer1 保存用）
    raw_payload: dict                             # 取得した生JSONをそのまま渡す
```

### ソース別マッピング

| フィールド | RSS | CryptoPanic | Playwright | Maxun |
|---|---|---|---|---|
| `external_id` | `entry.id` | `post.id` | URLのSHA256先頭16文字 | Maxunレコードid |
| `source_published_at` | `entry.published_parsed` | `post.published_at` | `<time>` タグ | 抽出フィールド |
| `raw_sentiment` | `None` | `post.votes.key` | `None` | `None` |
| `symbols` | 正規表現抽出 | `[c.code for c in post.currencies]` | 正規表現抽出 | 正規表現抽出 |
| `raw_payload` | `dict(entry)` | `post.__dict__` | `{title, body, url}` | Maxun APIレスポンス |

---

## 10. 実装フェーズ

| フェーズ | 内容 | 目標 |
|---|---|---|
| Phase 1 | WebSocket 約定取得 → 自前 OHLCV 生成 → 保存 | 価格データ基盤の確立 |
| Phase 2 | LPPLS worker → `lppls_states` 保存 | バブル特徴量の更新 |
| Phase 3 | RSS + CryptoPanic → raw_news → normalized_news | ニュース取得パイプライン確立 |
| Phase 4 | news_analysis_worker（LLM非同期処理） | 分析結果の蓄積開始 |
| Phase 5 | signal_service でシグナル統合 → 発注 | 初版戦略の稼働 |
| Phase 6 | Playwright で RSS未対応サイトをカバー | ニュースカバレッジ拡大 |
| Phase 7 | CRITICAL イベント即時発注 / LPPLS × tc_estimate 撤退ロジック | リスク管理の強化 |

---

## 11. 技術スタック確定版

| 用途 | 採用技術 | 備考 |
|---|---|---|
| 価格ストリーム | `ccxt.pro`（WebSocket） | 約定受信。REST は補完のみ |
| 価格発注 | `ccxt` | REST |
| OHLCV生成 | 自前 OHLCVAggregator | 約定ストリームから組み立て |
| LPPLS計算 | `lppls` ライブラリ | 1〜5分ごとに feature_service が実行 |
| ニュース取得 | `feedparser` + `httpx` + `playwright` | 優先順に採用 |
| DB（OLTP） | PostgreSQL + SQLAlchemy asyncio + Alembic | 既存構成 |
| 長期保管（将来） | Parquet / PyArrow | ニュース本文・分析ログの大量蓄積時 |
| サービス間通信 | `asyncio.Queue` | 初期はインプロセス。スケール時は Redis Stream |
| LLM | Claude / GPT / Gemini（既存 LLMClient） | 非同期ワーカーで呼び出し |
| スケジューラ | `asyncio.sleep` ループ | まず使う。必要なら APScheduler へ |
