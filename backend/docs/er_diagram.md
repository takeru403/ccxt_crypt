# ER図

## 概要

| テーブル | 役割 |
|---|---|
| `exchanges` | 取引所・証券会社マスタ |
| `assets` | 銘柄マスタ（crypto/stock/fx 共通） |
| `ohlcv` | ローソク足時系列データ |
| `accounts` | 取引口座 |
| `balances` | 残高スナップショット |
| `orders` | 注文ライフサイクル |
| `trades` | 約定履歴（注文の子） |
| `positions` | 現在保有ポジション |
| `strategies` | 戦略マスタ |
| `strategy_runs` | 戦略実行ログ |

## ER図

```mermaid
erDiagram
    exchanges {
        int id PK
        varchar name
        varchar market_type
        boolean is_sandbox
        timestamptz created_at
    }

    assets {
        int id PK
        int exchange_id FK
        varchar asset_type
        varchar symbol
        varchar base_asset
        varchar quote_asset
        numeric tick_size
        numeric lot_size
    }

    ohlcv {
        int asset_id PK_FK
        varchar timeframe PK
        timestamptz ts PK
        numeric open
        numeric high
        numeric low
        numeric close
        numeric volume
    }

    accounts {
        int id PK
        int exchange_id FK
        varchar name
        varchar account_type
        timestamptz created_at
    }

    balances {
        bigint id PK
        int account_id FK
        varchar currency
        numeric total
        numeric free
        numeric used
        timestamptz recorded_at
    }

    orders {
        bigint id PK
        int account_id FK
        int asset_id FK
        varchar exchange_order_id
        varchar side
        varchar order_type
        varchar status
        numeric amount
        numeric price
        numeric filled_amount
        numeric avg_fill_price
        numeric fee
        varchar fee_currency
        bigint strategy_run_id FK
        timestamptz placed_at
        timestamptz updated_at
        timestamptz closed_at
    }

    trades {
        bigint id PK
        bigint order_id FK
        varchar exchange_trade_id
        numeric price
        numeric amount
        numeric fee
        varchar fee_currency
        timestamptz executed_at
    }

    positions {
        bigint id PK
        int account_id FK
        int asset_id FK
        varchar side
        numeric amount
        numeric avg_entry_price
        numeric unrealized_pnl
        timestamptz updated_at
    }

    strategies {
        int id PK
        varchar name
        text description
        jsonb params
    }

    strategy_runs {
        bigint id PK
        int strategy_id FK
        int account_id FK
        int asset_id FK
        varchar status
        jsonb params_snapshot
        timestamptz started_at
        timestamptz stopped_at
        text error_msg
    }

    exchanges ||--o{ assets        : "has"
    exchanges ||--o{ accounts      : "has"
    assets    ||--o{ ohlcv         : "has"
    assets    ||--o{ orders        : "traded on"
    assets    ||--o{ positions     : "held as"
    assets    ||--o{ strategy_runs : "targeted by"
    accounts  ||--o{ balances      : "has"
    accounts  ||--o{ orders        : "places"
    accounts  ||--o{ positions     : "holds"
    accounts  ||--o{ strategy_runs : "runs"
    orders    ||--o{ trades        : "filled as"
    strategies ||--o{ strategy_runs : "has"
    strategy_runs ||--o{ orders    : "generates"
```

## データフロー

```
WebSocket (ccxt.pro)
    └─ TickerStream / OrderBookStream
           │
           ▼
    Strategy.on_tick()          ← シグナル判定
           │  ohlcv を参照
           ▼
    UseCase.execute()           ← 売買判断
           │  strategy_runs に記録
           ▼
    OrderRepository.place()     ← 発注
           │
           ▼
    orders → trades             ← 約定後に記録
           │
           ▼
    positions / balances 更新
```

## Enum一覧

| Enum | 値 |
|---|---|
| `market_type` | `crypto` / `stock` / `fx` |
| `asset_type` | `crypto_spot` / `crypto_future` / `stock` / `fx` |
| `account_type` | `spot` / `future` / `margin` / `cash` |
| `order_side` | `buy` / `sell` |
| `order_type` | `market` / `limit` / `stop` / `stop_limit` |
| `order_status` | `open` / `closed` / `canceled` / `rejected` / `expired` |
| `position_side` | `long` / `short` / `flat` |
| `run_status` | `running` / `stopped` / `error` |
