# ニュース取得・活用 設計ドキュメント

## 1. 概要

本ドキュメントでは以下の3点を定義する。

1. ニュース取得方法の比較と選定
2. 取得方法に依存しない汎用ニューススキーマ
3. ニュース情報を仮想通貨取引に活用するための戦略設計

---

## 2. ニュース取得方法の比較

### 2-1. RSS / Atom フィード + feedparser

| 項目 | 内容 |
|---|---|
| ライブラリ | `feedparser` |
| APIキー | 不要 |
| コスト | 無料 |
| 向いているサイト | CoinTelegraph, CoinDesk, Bitcoin Magazine, CoinPost（日本語）|
| 取得できる情報 | タイトル・URL・公開日時・サマリ |
| センチメント | なし（LLMで後付け） |
| asyncio対応 | `aiohttp` でフィード取得 → `feedparser` でパース の2段構え |

**主要フィードURL**

```
CoinTelegraph  : https://cointelegraph.com/rss
CoinDesk       : https://www.coindesk.com/arc/outboundfeeds/rss/
Bitcoin Magazine: https://bitcoinmagazine.com/feed
CoinPost (ja)  : https://coinpost.jp/?feed=rss2
```

**制約**: feedparser 自体は同期ライブラリ。大量フィード（10k+ entries）では ElementTree の方が高速。

---

### 2-2. CryptoPanic API

| 項目 | 内容 |
|---|---|
| エンドポイント | `https://cryptopanic.com/api/v2/posts/` |
| APIキー | 必要（無料登録で取得可） |
| コスト | 無料枠あり |
| 向いているケース | 銘柄別フィルタ、センチメント付きニュースの一次収集 |
| 取得できる情報 | タイトル・URL・公開日時・currencies・votes（bullish/bearish/important） |
| センチメント | あり（投票ベース: `bullish` / `bearish` / `important`） |

**リクエスト例**

```
GET https://cryptopanic.com/api/v2/posts/?auth_token=TOKEN&currencies=BTC,ETH&filter=hot
```

`raw_sentiment` として `NewsArticle.raw_sentiment` に直接格納できる。

---

### 2-3. Playwright（Pythonライブラリ）

| 項目 | 内容 |
|---|---|
| ライブラリ | `playwright` (`pip install playwright`) |
| APIキー | 不要 |
| コスト | 無料（サーバーコストのみ） |
| 向いているサイト | JavaScript レンダリングが必要なSPA、RSS未提供の国内メディア |
| 取得できる情報 | ページ全文・タイトル・公開日時（DOM解析） |
| asyncio対応 | ネイティブ対応（`async_playwright`） |

**使いどころ**: feedparser や API では取れない国内取引所の公式ブログ・プレスリリース等。

```python
from playwright.async_api import async_playwright

async with async_playwright() as p:
    browser = await p.chromium.launch()
    page = await browser.new_page()
    await page.goto("https://example-crypto-media.jp/news/")
    title = await page.text_content("h1")
    body = await page.text_content("article")
```

**注意点**:
- 対象サイトの `robots.txt` と利用規約を必ず確認すること
- リクエスト間隔は最低30秒〜1分程度に抑える
- ヘッドレスブラウザはリソース消費が大きい（常時起動は避ける）

---

### 2-4. Maxun（ノーコードWebスクレイピングプラットフォーム）

| 項目 | 内容 |
|---|---|
| リポジトリ | [getmaxun/maxun](https://github.com/getmaxun/maxun) |
| 動作方式 | 自前Dockerコンテナで起動、RESTful API経由でPythonから呼び出す |
| APIキー | 不要（セルフホスト） |
| コスト | 無料（OSS） |
| SDK | Node.js SDK / CLI（Pythonネイティブなし） → REST API経由で使用 |
| MCP対応 | あり（将来的にLLMエージェントから直接呼び出し可能） |

**Pythonからの利用イメージ**

```
[Maxun コンテナ] ← スクレイピング定義をGUI/APIで登録
      ↓ REST API
[Python NewsFetcher] ← httpxでMaxun APIを呼び出し結果を取得
      ↓
RawNewsItem に変換して保存
```

**向いているケース**:
- 定期的に構造が変わるサイトのスクレイピングをGUIで管理したい場合
- Playwright を直接書くのが手間なサイトを LLM-powered 抽出に任せたい場合

---

### 2-5. 取得方法の選定マトリクス

| 方法 | コスト | セットアップ難度 | センチメント | 日本語 | JS対応 | 推奨優先度 |
|---|---|---|---|---|---|---|
| RSS + feedparser | 無料 | 低 | なし | ◎ | ✗ | ★★★ まず使う |
| CryptoPanic API | 無料枠 | 低 | あり | △ | ✗ | ★★★ 同時導入 |
| Playwright | 無料 | 中 | なし | ◎ | ◎ | ★★ 必要に応じて |
| Maxun | 無料 | 高 | なし | ◎ | ◎ | ★ 管理コストと相談 |
| NewsAPI.org | 無料枠100件/日 | 低 | なし | △ | ✗ | ★ 補完的に |

---

## 3. 汎用ニューススキーマ設計

### 3-1. 設計思想

取得方法（RSS / API / Playwright / Maxun）を差し替えても、後続のLLM分析・DB保存・戦略判定が**変更なしで動く**ことを保証する。
`NewsFetcher` Protocol の `fetch()` が返す型として `RawNewsItem` を唯一の出口とする。

```
[RssFetcher]        ─┐
[CryptoPanicFetcher] ─┼→ RawNewsItem → NewsArticleRepository.save() → DB
[PlaywrightFetcher]  ─┤
[MaxunFetcher]       ─┘
```

### 3-2. RawNewsItem スキーマ（現行 + 拡張案）

```python
class RawNewsItem(BaseModel):
    # --- 識別 ---
    source_name: str
    # 例: "CoinTelegraph RSS", "CryptoPanic API", "Playwright/CoinPost"

    external_id: str | None
    # ソース固有ID。RSSならentry.id、CryptoPanicならpost.id、
    # Playwright/Maxunならスクレイプ先URLのハッシュ等。
    # Noneの場合はurlをキーとして重複排除する。

    # --- コンテンツ ---
    title: str
    summary: str | None
    # RSSならdescription、Playwrightなら本文先頭N文字

    url: Url
    published_at: datetime | None

    # --- メタ ---
    language: str = "en"
    # ISO 639-1: "en" / "ja" など。LLMのプロンプト言語切り替えに使う。

    content_type: ContentType = ContentType.ARTICLE
    # "article" | "press_release" | "social" | "regulatory"
    # 戦略側でニュース種別ごとに重み付けするために使う。

    raw_sentiment: str | None = None
    # CryptoPanicなら"bullish"/"bearish"/"important"。
    # RSS/Playwrightはソースが提供しないためNone。

    symbols: list[str] = []
    # 関連銘柄シンボル。CryptoPanicはcurrenciesフィールドで得られる。
    # RSSの場合はタイトルから正規表現で抽出するか、LLMに委ねる。

    importance_hint: ImportanceLevel = ImportanceLevel.NORMAL
    # "low" | "normal" | "high" | "critical"
    # CryptoPanicのvotes数やfeedのカテゴリから推定してセットする。
    # 戦略側がLLM分析の優先度キューに使う。
```

### 3-3. 追加Enum定義

```python
class ContentType(str, enum.Enum):
    ARTICLE      = "article"       # 一般記事
    PRESS_RELEASE = "press_release" # プレスリリース・公式発表
    SOCIAL       = "social"        # SNS・Redditなど（将来拡張）
    REGULATORY   = "regulatory"    # 規制・法律関連（重要度高）

class ImportanceLevel(str, enum.Enum):
    LOW      = "low"
    NORMAL   = "normal"
    HIGH     = "high"
    CRITICAL = "critical"   # ハッキング・規制禁止など即時対応が必要なイベント
```

### 3-4. ソース別マッピング早見表

| フィールド | RSS+feedparser | CryptoPanic API | Playwright | Maxun |
|---|---|---|---|---|
| `source_name` | フィードURL由来の固定値 | `"CryptoPanic API"` | サイト名を固定値 | Maxunロボット名 |
| `external_id` | `entry.id` | `post.id` | URLのSHA256先頭16文字 | Maxun側のレコードID |
| `title` | `entry.title` | `post.title` | DOM `<h1>` | 抽出フィールド |
| `summary` | `entry.summary` | `post.metadata.description` | 本文先頭300文字 | 抽出フィールド |
| `url` | `entry.link` | `post.url` | 現在のページURL | 抽出フィールド |
| `published_at` | `entry.published_parsed` | `post.published_at` | `<time>` タグ | 抽出フィールド |
| `raw_sentiment` | `None` | `post.votes.key` | `None` | `None` |
| `symbols` | 正規表現抽出 | `[c.code for c in post.currencies]` | 正規表現抽出 | 正規表現抽出 |
| `language` | フィードのlang属性 | `"en"` | hreflang属性 | 設定値 |
| `content_type` | `"article"` | `"article"` | ドメイン別設定 | ロボット別設定 |
| `importance_hint` | `"normal"` | votes数で推定 | `"normal"` | `"normal"` |

---

## 4. ニュースを仮想通貨取引に活用する方法

### 4-1. アーキテクチャ全体像

```
[ニュース取得スケジューラ]  ← 15分〜1時間ごとに非同期実行
        │
        ▼
  RawNewsItem
        │
        ▼
[重複チェック] → 既存ならスキップ
        │
        ▼
[ImportanceLevel判定]
  CRITICAL → 即時LLM分析キューへ投入
  HIGH以下 → 通常バッチキューへ
        │
        ▼
[NewsAnalysisUseCase]
  LLMClient.completion(TradingSignal)
  入力: title + summary + 直近24h OHLCVサマリ
  出力: sentiment / confidence / reasoning
        │
        ▼
  news_analysis テーブルへ保存
        │
        ▼
[Strategy.on_tick()]  ← OHLCVティックごとに実行
  直近N件の news_analysis を参照
  → 合成センチメントスコアを算出
  → テクニカルシグナルと統合して発注判定
```

### 4-2. 合成センチメントスコア

直近 `T` 時間以内のニュース分析から加重スコアを計算する。

```python
def composite_sentiment_score(analyses: list[NewsAnalysisEntity], window_hours: int = 6) -> float:
    """
    戻り値: -1.0 (強いbearish) 〜 +1.0 (強いbullish)
    0.0 は neutral または分析なし
    """
    if not analyses:
        return 0.0

    sentiment_map = {
        NewsSentiment.BULLISH: 1.0,
        NewsSentiment.NEUTRAL: 0.0,
        NewsSentiment.BEARISH: -1.0,
    }
    total_weight = 0.0
    weighted_sum = 0.0

    for a in analyses:
        age_hours = (datetime.now(UTC) - a.analyzed_at).total_seconds() / 3600
        time_decay = max(0.0, 1.0 - age_hours / window_hours)  # 古いほど重みを下げる
        weight = float(a.confidence.value) * time_decay

        importance = get_importance(a.article_id)  # DBから取得
        if importance == ImportanceLevel.CRITICAL:
            weight *= 3.0
        elif importance == ImportanceLevel.HIGH:
            weight *= 1.5

        weighted_sum += sentiment_map[a.sentiment] * weight
        total_weight += weight

    return weighted_sum / total_weight if total_weight > 0 else 0.0
```

### 4-3. 発注フィルタとしての使い方（テクニカル × ニュース統合）

```
[テクニカルシグナル]          [ニュースセンチメント]
  RSI < 30 → 買いシグナル  ×  score > +0.3 → 確認
  MACD クロス → 買いシグナル ×  score > 0.0  → 通過
  LPPLS バブル検出 → 売り   ×  score < -0.2 → 確認
```

| テクニカル | ニューススコア | 判定 |
|---|---|---|
| 買い | +0.3以上 | 発注（強い確信） |
| 買い | -0.1〜+0.3 | 発注（標準） |
| 買い | -0.3以下 | 見送り（ニュースが逆方向） |
| 売り | -0.3以下 | 発注（強い確信） |
| 売り | +0.3以上 | 見送り（ニュースが逆方向） |

### 4-4. イベント分類による即時対応（CRITICAL検出）

LLMに `EventType` も同時に分類させることで、特定イベントを即時トリガーにできる。

```python
class EventType(str, enum.Enum):
    REGULATION     = "regulation"    # 規制発表（禁止・承認）→ 大きな価格変動の先行指標
    HACK_EXPLOIT   = "hack_exploit"  # ハッキング・エクスプロイト → 即時売りシグナル候補
    ETF_APPROVAL   = "etf_approval"  # ETF承認 → 強い買いシグナル候補
    PARTNERSHIP    = "partnership"   # 大手企業との提携 → 中程度の買いシグナル
    UPGRADE_FORK   = "upgrade_fork"  # プロトコルアップグレード → 短期ボラティリティ上昇
    MARKET_GENERAL = "market_general"# 一般的な市況コメント → 重み低め
    NONE           = "none"

class TradingSignal(BaseModel):
    sentiment: NewsSentiment
    confidence: float
    event_type: EventType = EventType.NONE   # 追加
    reasoning: str
```

**CRITICAL 即時トリガー例**

```python
if signal.event_type in (EventType.HACK_EXPLOIT,) and signal.confidence > 0.8:
    # ポジションを即時クローズしてリスク回避
    await usecase.close_all_positions(asset_id=asset_id)

if signal.event_type == EventType.ETF_APPROVAL and signal.confidence > 0.85:
    # 通常より大きめのロットで買い発注
    await usecase.place_order(side=OrderSide.BUY, size_multiplier=1.5)
```

### 4-5. センチメント反転（トレンド転換）の検出

```python
def detect_sentiment_reversal(
    recent: list[NewsAnalysisEntity],   # 直近2時間
    previous: list[NewsAnalysisEntity], # その前2時間
) -> bool:
    """
    bearish → bullish、または bullish → bearish の反転を検出する。
    反転直後はトレンド転換の可能性が高く、エントリーの好機になりやすい。
    """
    score_recent = composite_sentiment_score(recent, window_hours=2)
    score_prev = composite_sentiment_score(previous, window_hours=2)
    return (score_prev < -0.3 and score_recent > 0.2) or \
           (score_prev > 0.3 and score_recent < -0.2)
```

### 4-6. ニュース活用の注意点

| リスク | 対策 |
|---|---|
| フェイクニュース・誤報 | confidence閾値を高めに設定（>0.75）。複数ソースで同一イベントが報告された場合のみトリガー |
| LLMの遅延 | CRITICAL判定のニュースはバッチと別キューで優先処理 |
| ニュースと価格の時差 | 発表からN分以内のニュースのみ参照（古いニュースは市場に織り込み済み） |
| 過剰フィッティング | ニュースシグナル単独で発注せず、テクニカルシグナルとの AND 条件を必須にする |
| APIレート制限 | 各フェッチャーにリトライ・バックオフ・キャッシュを実装 |

---

## 5. 実装優先順位

| フェーズ | 内容 |
|---|---|
| Phase 1 | RSS(feedparser) + CryptoPanic → `RawNewsItem` → DB保存 |
| Phase 2 | LLM分析（`TradingSignal` + `EventType`）→ `news_analysis` 保存 |
| Phase 3 | `Strategy.on_tick()` に合成センチメントスコアを組み込み |
| Phase 4 | Playwright で RSS未対応サイトをカバー |
| Phase 5 | CRITICAL イベント即時発注ロジックの実装と検証 |
| Phase 6 | Maxun を検討（管理コストと費用対効果を見て判断） |
