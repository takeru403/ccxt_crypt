# データパイプライン

このドキュメントではデータの流れを「取引パイプライン」と「ニュース分析パイプライン」に分けて説明します。

---

## 取引パイプライン

### 全体フロー

```
取引所 (Bybit 等)
    │
    │ CCXT (REST / WebSocket)
    ▼
┌─────────────────────────────────────┐
│         market_data_service         │
│  OHLCV データを取得・保存           │
│  ohlcv テーブルに UPSERT            │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│         feature_service             │
│  1〜5分足確定ごとに LPPLS 再計算    │
│  lppls_states テーブルに保存        │
│  （signal_service は読むだけ）      │
└──────────────┬──────────────────────┘
               │
               ├──────────────────────────────────┐
               ▼                                  ▼
┌──────────────────────────┐   ┌──────────────────────────────┐
│      signal_service      │   │     news_analysis_worker     │
│  lppls_states +          │   │  LLM分析を非同期で先行実行   │
│  lead_lag_signals +      │◄──│  news_analysis テーブルに保存│
│  news_analysis           │   └──────────────────────────────┘
│  を統合してシグナル生成  │
└──────────────┬───────────┘
               │
               ▼
┌─────────────────────────────────────┐
│        execution_service            │
│  リスク管理チェック                 │
│  発注 → orders/trades 保存          │
│  Slack 通知                         │
└─────────────────────────────────────┘
```

### サービスごとの処理頻度

| サービス | 処理頻度 | 役割 |
|----------|----------|------|
| market_data_service | リアルタイム（秒〜分） | OHLCV取得・保存 |
| feature_service | 1〜5分ごと（足確定時） | LPPLS計算・保存 |
| news_ingestion | 15分〜1時間ごと | ニュース取得・保存 |
| news_analysis_worker | 非同期・キュー処理 | LLM分析・保存 |
| signal_service | 足確定ごと | シグナル統合 |
| execution_service | シグナル発火時 | 発注・約定管理 |

---

## OHLCV データフロー

### 差分取得の仕組み

```
1. DB から asset_id + timeframe の最新 ts を取得
2. 「最新 ts から現在まで」を CCXT で取得（ページネーション対応）
3. bulk_save() で UPSERT（既存レコードは上書き）
```

```python
# SyncOHLCVUseCase の処理イメージ
latest_ts = await ohlcv_repo.find_latest_ts(asset_id, timeframe)
since_ms = int(latest_ts.timestamp() * 1000) if latest_ts else None
candles = await ccxt_client.fetch_ohlcv(asset_id, symbol, timeframe, since_ms, limit)
await ohlcv_repo.bulk_save(candles)
```

### ヒストリカルデータ全件取得

```bash
# 2024年の1時間足を全件取得（内部でページネーション）
uv run ccxt-crypt trading sync-ohlcv-range 1 "BTC/USDT" 1h 2024-01-01 2024-12-31
```

---

## 戦略実行フロー

### StrategyContext の構築

```
1. params から asset_id を抽出
2. DB から OHLCV・アセット情報・セクター定義・LPPLS状態を一括取得
3. StrategyContext（frozen）を構築
4. strategy.validate(context) → パラメータ検証
5. strategy.compute(context) → SignalResult を返す
```

### SignalResult の構造

```python
@dataclass(frozen=True)
class SignalResult:
    signals: list[AssetSignal]  # アセットごとのシグナル

@dataclass(frozen=True)
class AssetSignal:
    asset_id: int
    direction: SignalDirection   # LONG / SHORT / NEUTRAL
    confidence: Confidence       # 0.0〜1.0
    weight: float               # ポートフォリオウェイト
    metadata: dict              # 戦略固有の追加情報
```

### バックテストフロー

```
1. 指定期間の OHLCV を DB から取得
2. ウォークフォワード方式でスライディングウィンドウを移動
3. 各ウィンドウでシグナルを計算 → 仮発注 → PnL計算
4. BacktestResult VO（トレード一覧・シャープレシオ・最大DD等）を返す
```

---

## ニュース分析パイプライン

### 全体フロー（3層構造）

```
RSS フィード / Maxun
    │
    ▼
┌─────────────────────────────────────────────────┐
│  Layer 1: raw_news テーブル                     │
│  ・生JSON/XMLをそのまま保存                     │
│  ・(source_name, external_id) でUNIQUE制約      │
│  ・再分析時の起点となる不変のアーカイブ         │
└──────────────────────┬──────────────────────────┘
                       │ 正規化・重複排除
                       ▼
┌─────────────────────────────────────────────────┐
│  Layer 2: normalized_news テーブル              │
│  ・content_hash = SHA256(title + canonical_url) │
│    で重複排除                                   │
│  ・canonical_url はトラッキングパラメータ除去   │
│  ・event_key で複数ソースの同一イベントをまとめ │
│  ・3つの時刻を保持（詳細は後述）               │
└──────────────────────┬──────────────────────────┘
                       │ LLM分析（非同期ワーカー）
                       ▼
┌─────────────────────────────────────────────────┐
│  Layer 3: news_analysis テーブル                │
│  ・direction: BULLISH / BEARISH / NEUTRAL       │
│  ・confidence: 0.0〜1.0                         │
│  ・novelty: LOW / NORMAL / HIGH                 │
│  ・event_type: REGULATION / HACK_EXPLOIT / ...  │
│  ・reasoning: LLMの判断根拠（監査ログ）         │
│  ← 戦略が参照するのはここだけ                  │
└──────────────────────┬──────────────────────────┘
                       │ 価格インパクト測定
                       ▼
┌─────────────────────────────────────────────────┐
│  news_price_impact テーブル                     │
│  ・ニュース後 1h / 4h / 24h の実際の価格変動   │
│  ・LLM予測（direction）との一致/不一致を記録   │
│  ・ソース別・イベント種別の精度トラッキング     │
└─────────────────────────────────────────────────┘
```

### 時刻フィールドの使い分け

normalized_news には3種類の時刻フィールドがある。それぞれ意味が異なる。

| フィールド | 意味 | 使いどころ |
|-----------|------|-----------|
| `source_published_at` | 元記事の公開時刻（ソースが言っている時刻） | ニュースの絶対的な鮮度判断 |
| `ingested_at` | システムが取得した時刻 | 「いつ自分が知れたか」＝優位性の判断 |
| `first_seen_at` | 重複排除後、最初に同一イベントを観測した時刻 | イベントの実質的な初報時刻 |

**戦略が「直近Nh以内のニュース」を参照する際は `ingested_at` を使う**。
`source_published_at` が古くても `ingested_at` が最近なら、戦略はそのニュースをまだ知らない可能性がある。

### ニュース取得メソッド

| FetchMethod | 実装クラス | 特徴 |
|-------------|-----------|------|
| RSS | `RSSNewsFetcher` | feedparser で XML をパース。APIキー不要 |
| MAXUN | `MaxunNewsFetcher` | Maxun REST API 経由でブラウザ自動化スクレイピング |

Maxun はノーコードで スクレイピング定義を管理できる OSS ツール。
サイト構造が変わってもPythonコードを触らずに対応できる。

### スクレイパー設定の登録

```bash
# RSSソースの登録
uv run ccxt-crypt news register-scraper \
  "CoinTelegraph" \
  "https://cointelegraph.com" \
  "https://cointelegraph.com/rss" \
  --fetch-method rss

# Maxunロボットの登録
uv run ccxt-crypt news register-scraper \
  "CoinDesk" \
  "https://www.coindesk.com" \
  "https://www.coindesk.com/news" \
  --fetch-method maxun \
  --robot-id "your-maxun-robot-id"
```

### LLM分析のシグナル重み付け

novelty（新規性）と market_scope（影響範囲）で重みを補正する。

```python
def effective_signal_weight(analysis: NewsAnalysisEntity) -> float:
    novelty_multiplier = {"low": 0.2, "normal": 1.0, "high": 1.8}
    scope_multiplier = {
        "regulation": 1.5,        # マクロ影響大
        "macro": 1.3,
        "single_asset": 1.0,
        "exchange_specific": 0.7, # 特定取引所の話は影響範囲が狭い
    }
    return (
        float(analysis.confidence)
        * novelty_multiplier[analysis.novelty]
        * scope_multiplier[analysis.market_scope]
    )
```

焼き直し記事（novelty=low）は strong bullish でも価格への影響が小さいため割引く。

---

## LPPLS × ニュース × モメンタムの統合シグナル

3つのシグナルを組み合わせた発注判断テーブル:

| LPPLS確信度 | ニューススコア | モメンタム | 判定 |
|-------------|--------------|------------|------|
| < 0.4 | any | 正 | 通常順張り（LPPLSは無視） |
| 0.4〜0.7 | > +0.2 | 正 | 順張り継続 |
| 0.4〜0.7 | < -0.2 | 正 | 見送り（ニュースが逆向き） |
| > 0.7 | > +0.2 AND novelty=high | 正 | 乗り遅れ注意で小ロット継続 |
| > 0.7 | < -0.3 OR hack/regulation | any | **即時縮小・撤退** |
| tc_estimate まで < 2h | any | any | **ポジション縮小開始** |

---

## 価格インパクト測定フロー

LLM予測精度を定量検証するためのパイプライン。

```
1. news_price_impact から price_24h_after が NULL のレコードを取得
   （取得済みだが未測定のレコード）
2. measured_at を基準に 1h / 4h / 24h 後の OHLCV を取得
3. 変動率を計算
   |変動率| > 0.5% → UP or DOWN
   |変動率| ≤ 0.5% → FLAT
4. LLM の direction（BULLISH/BEARISH/NEUTRAL）と比較
5. prediction_correct フラグを更新
```

これにより「どのソース・どのイベント種別でLLMが当たりやすいか」を定量的に把握できる。
精度の低いソースの信頼性スコアを自動で下げる仕組みの基礎になる。

---

## パラメータ最適化フロー

```
1. パラメータ空間を定義
   例: {"window_days": [30, 60, 120], "short_threshold": [0.6, 0.7, 0.8]}

2. 最適化エンジンを選択
   - GridSearchOptimizer: 全組み合わせ（小規模向け）
   - RandomSearchOptimizer: ランダムサンプリング
   - OptunaOptimizer: ベイズ最適化（高次元・複雑な目的関数向け）

3. 各パラメータセットでバックテストを実行し、目的関数（シャープレシオ等）を評価

4. 最良パラメータを返す
```

```bash
uv run ccxt-crypt trading optimize \
  --asset-id 1 \
  --strategy lppls \
  --params '{"window_days": [30, 60, 120], "short_threshold": [0.6, 0.7, 0.8]}' \
  --optimizer optuna \
  --n-trials 50
```
