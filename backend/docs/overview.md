# ccxt_crypt プロジェクト概要

## このプロジェクトとは

`ccxt_crypt` は暗号通貨・株式市場向けの**自動取引ボット**です。
以下の3つの柱から構成されています。

```
┌─────────────────────────────────────────────────┐
│                   ccxt_crypt                    │
│                                                 │
│   定量戦略エンジン    ニュース分析パイプライン   │
│   （LPPLS・Lead-Lag）  （LLMセンチメント分析）   │
│             ↓               ↓                  │
│        シグナル統合 → 自動発注ループ             │
└─────────────────────────────────────────────────┘
```

**コードを読まなくても使い始められる**ように、このドキュメントでプロジェクトの全体像を説明します。

---

## 主な機能

### 1. 定量戦略エンジン

| 戦略名 | 概要 | 参照ドキュメント |
|--------|------|-----------------|
| **LPPLS** | バブル崩壊を対数周期べき乗則で検知。バブル確信度（0〜1）を出力し、高確信度でSHORT、低確信度でLONG | [strategies.md](strategies.md) |
| **Lead-Lag** | 米国株セクターの動きを先行指標として日本株セクターのリターンを予測。部分空間正則化PCAを使用 | [strategies.md](strategies.md) |
| **Composite** | 上記2戦略を合成。LPPLS→Lead-Lagのフィルター接続、または加重アンサンブル | [strategies.md](strategies.md) |

### 2. ニュース分析パイプライン

1. **取得**: RSS / Maxun（ブラウザ自動化）でニュースを収集
2. **正規化**: 重複排除・URLクリーニング・イベントグルーピング
3. **LLM分析**: 方向性（BULLISH/BEARISH/NEUTRAL）・信頼度・イベント種別を構造化出力
4. **価格インパクト検証**: ニュース後1h/4h/24hの実際の価格変動とLLM予測を比較

### 3. 自動発注ループ

- 戦略シグナル + リスク管理（最大DD・ポジションサイズ） → 自動発注
- 対応取引所: Bybit（CCXT経由で拡張可能）
- Slack通知: 注文成功・エラー・高確信度シグナル

---

## クイックスタート

```bash
# 1. 環境変数を設定
cp .env.example .env
# BYBIT_API_KEY, DATABASE_URL 等を設定

# 2. DBを起動・マイグレーション
just db-up
just db-migrate

# 3. アセット登録
uv run ccxt-crypt trading setup-asset bybit "BTC/USDT" crypto_spot

# 4. OHLCVデータ取得
uv run ccxt-crypt trading sync-ohlcv 1 "BTC/USDT" 1h 1000

# 5. バックテスト
uv run ccxt-crypt trading backtest 1 lppls 1h 2024-01-01 2024-12-31
```

詳細なコマンド説明: [cli.md](cli.md)

---

## 技術スタック

| カテゴリ | 採用技術 |
|----------|----------|
| 言語 | Python 3.13+ |
| パッケージ管理 | uv |
| 取引所API | CCXT 4.5+ |
| ORM | SQLAlchemy 2.0 async |
| DB | PostgreSQL 16+ |
| バリデーション | Pydantic 2.x |
| 数値計算 | NumPy / SciPy |
| CLI | Typer |
| リント | Ruff |

---

## ドキュメント一覧

| ファイル | 内容 |
|----------|------|
| [overview.md](overview.md) | **本ファイル** - プロジェクト全体の概要 |
| [architecture.md](architecture.md) | DDDアーキテクチャ・レイヤー構成・設計パターン |
| [pipeline.md](pipeline.md) | データフロー・ニューストレードパイプライン詳細 |
| [strategies.md](strategies.md) | 各戦略のアルゴリズム詳細 |
| [cli.md](cli.md) | CLIコマンドリファレンス |
| [system_design.md](system_design.md) | 旧設計ドキュメント（参考） |
| [er_diagram.md](er_diagram.md) | ER図 |
