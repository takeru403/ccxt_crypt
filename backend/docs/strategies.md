# 戦略リファレンス

## 登録済み戦略一覧

| 戦略名（CLI指定） | クラス | 概要 |
|------------------|--------|------|
| `lppls` | `LpplsStrategy` | バブル検知によるL/Sシグナル |
| `lead_lag` | `LeadLagStrategy` | 日米業種リードラグシグナル |
| `lppls_filtered_lead_lag` | `CompositeStrategy` (Filter) | LPPLSがバブル未検知のときのみLeadLagを採用 |
| `ensemble` | `CompositeStrategy` (Average) | LPPLS + LeadLagの加重アンサンブル |

---

## LPPLS 戦略

### 概要

**Log-Periodic Power Law Singularity（LPPLS）** は、バブル崩壊前に価格が示す「対数周期振動」パターンを検出するモデルです。
崩壊の確信度（0〜1）を出力し、これをそのままL/Sシグナルとして利用します。

### アルゴリズム

```
価格モデル:
ln(p(t)) = A + B*(tc - t)^m + C*(tc - t)^m * cos(ω*ln(tc - t) - φ)

パラメータ:
  tc   : 臨界時刻（バブル崩壊予測時刻）
  m    : べき乗指数（0.1 < m < 0.9）
  ω    : 対数周期振動周波数（6 < ω < 13）
  φ    : 位相オフセット
  A, B, C : 振幅・オフセット
```

最適化は2段階:
1. `scipy.differential_evolution` で大域探索（seed=42で再現性確保）
2. `L-BFGS-B` で局所精緻化

`A, B, C` は非線形パラメータを固定した上で最小二乗法で算出。

### シグナル生成ロジック

```
bubble_confidence > short_threshold(0.7) → SHORT（バブル崩壊が近い）
bubble_confidence < long_threshold(0.3)  → LONG（バブル形成初期）
それ以外                                 → NEUTRAL
```

### パラメータ

| パラメータ | デフォルト | 説明 |
|-----------|-----------|------|
| `asset_ids` | - | シグナル対象アセットID（必須） |
| `window_days` | 252 | フィッティング窓（日数） |
| `short_threshold` | 0.7 | SHORTに転じるバブル確信度の閾値 |
| `long_threshold` | 0.3 | LONGに転じるバブル確信度の閾値 |

### 使用例

```bash
# バックテスト
uv run ccxt-crypt trading backtest 1 lppls 1h 2024-01-01 2024-12-31

# ライブトレード
uv run ccxt-crypt trading live-trade \
  --account-id 1 \
  --asset-id 1 \
  --symbol "BTC/USDT" \
  --strategy lppls
```

### 注意事項

- LPPLS計算は重い（`differential_evolution` は数秒かかる）。
  ライブトレードでは `feature_service` が事前計算し `lppls_states` テーブルに保存、
  `signal_service` はDBを読むだけにする設計推奨（[system_design.md](system_design.md) 参照）。

---

## Lead-Lag 戦略

### 概要

日本株セクターの**翌営業日リターンを予測**する戦略です。

**基本的なアイデア**: 米国株市場は日本市場より先に取引が終わる。
米国の業種別パフォーマンスを当日に観測し、翌日の日本市場の動きを予測できる。

**参考論文**: 中川慧 et al., 「部分空間正則化付き主成分分析を用いた日米業種リードラグ投資戦略」, SIG-FIN-036-13

### アルゴリズム

```
ステップ1: 推定ウィンドウ L 期間の標準化リターンを構築
  Z_U: 米国セクター、Z_J: 日本セクターを標準化 (z-score)

ステップ2: 相関行列 C_t を計算
  C_t = Z^T @ Z / L

ステップ3: 事前部分空間 V_0 を構築
  先見知識（グローバル共通因子・国スプレッド・シクリカル/ディフェンシブ）を
  SectorDefinition.is_cyclical フラグから反映

ステップ4: 正則化相関行列を計算
  C_reg = λ * C_0 + (1 - λ) * C_t
  （λ が大きいほど事前知識に強く引き寄せる）

ステップ5: 上位 K 固有ベクトルを抽出
  C_reg の上位 K 固有ベクトル → [V_{U,t}^K | V_{J,t}^K] に分割

ステップ6: シグナル生成
  f_t = V_{U,t}^K^T @ z_{U,t}     （米国当日リターンの因子スコア）
  z_{J,t+1} = V_{J,t}^K @ f_t     （日本側への写像 ≒ 翌日リターン予測）

ステップ7: ポートフォリオウェイト決定
  上位 q 割をロング (+1/n_long)
  下位 q 割をショート (-1/n_short)
```

### パラメータ

| パラメータ | デフォルト | 説明 |
|-----------|-----------|------|
| `us_asset_ids` | - | 米国セクターアセットID（必須） |
| `jp_asset_ids` | - | 日本セクターアセットID（必須） |
| `window_days` | 60 | ローリングウィンドウ（日数） |
| `n_factors` | 3 | 抽出する主成分数 K |
| `regularization` | 0.9 | 正則化強度 λ（0=データのみ、1=事前知識のみ） |
| `quantile` | 0.3 | ロング・ショートに割り当てる上下分位点 |

### 使用前の準備

1. 米国・日本のセクターETFをアセットとして登録
2. `sector_definitions` テーブルに `is_cyclical` フラグを設定
3. 各アセットにセクターIDを紐付け

```bash
# 米国セクターETFを登録
uv run ccxt-crypt trading setup-asset bybit "XLK/USD" stock  # テクノロジー

# 日本セクターETFを登録
uv run ccxt-crypt trading setup-asset bybit "1615.T" stock    # 金融
```

---

## Composite 戦略

### 概要

複数の戦略シグナルを合成します。現在2種類の合成方式があります。

### FilterCombiner（フィルター方式）

**gate 戦略が通過を許可した場合のみ main 戦略のシグナルを採用**します。

```
登録名: "lppls_filtered_lead_lag"

gate: LpplsStrategy
  bubble_confidence < 0.7 → 通過（バブルでない）
  bubble_confidence ≥ 0.7 → ブロック（バブル崩壊リスクあり）

main: LeadLagStrategy
  gateが通過した場合のみシグナルを出す
  gateがブロックした場合は NEUTRAL を返す
```

**使い所**: LeadLag（順張り戦略）を使いたいが、バブル崩壊リスクがある局面では発動させたくない場合。

### AverageScoreCombiner（アンサンブル方式）

**複数戦略の confidence 加重平均スコア**でシグナルを決定します。

```
登録名: "ensemble"

戦略1: LpplsStrategy   → signal_score, confidence
戦略2: LeadLagStrategy → signal_score, confidence

統合:
  avg_score = Σ(signal_score_i * confidence_i) / Σ(confidence_i)
  avg_score > long_threshold  → LONG
  avg_score < short_threshold → SHORT
  それ以外                    → NEUTRAL
```

**使い所**: 単一戦略より安定したシグナルが欲しい場合。どちらか一方が強いシグナルを出しても、もう一方が弱ければ発動しない。

---

## 戦略のパフォーマンス指標

バックテスト結果で確認できる指標:

| 指標 | 説明 |
|------|------|
| 総リターン | バックテスト期間の累積損益 |
| シャープレシオ | リスク調整済みリターン（高いほど良い） |
| 最大ドローダウン | ピークからの最大下落幅 |
| 勝率 | 利益トレードの割合 |
| プロフィットファクター | 総利益 / 総損失 |
| 平均ホールド期間 | 1ポジションの平均保有時間 |

---

## 新しい戦略を追加する

`TradingStrategy` Protocol を実装するだけで追加できます。

```python
# backend/src/domain/strategies/my_strategy.py

from backend.src.domain.ports.strategy import TradingStrategy
from backend.src.domain.value_objects.strategy_context import StrategyContext
from backend.src.domain.value_objects.signal_result import SignalResult, AssetSignal

class MyStrategy:
    def validate(self, context: StrategyContext) -> None:
        if "my_param" not in context.params:
            raise InvalidStrategyParameterError("my_param is required")

    def compute(self, context: StrategyContext) -> SignalResult:
        signals = []
        for asset_id in context.params["asset_ids"]:
            candles = context.ohlcv_by_asset[asset_id]
            # ... シグナル計算 ...
            signals.append(AssetSignal(
                asset_id=asset_id,
                direction=SignalDirection.LONG,
                confidence=Confidence(Decimal("0.8")),
                weight=1.0,
            ))
        return SignalResult(signals=signals)
```

```python
# backend/src/usecase/trading/strategy_registry.py に追加
def build_default() -> "StrategyRegistry":
    return StrategyRegistry({
        # ... 既存 ...
        "my_strategy": MyStrategy(),
    })
```
