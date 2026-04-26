# GMO Coin API 仕様書

> 公式ドキュメント: https://api.coin.z.com/docs/#outline

---

## ベースURL

| 種別 | URL |
|------|-----|
| Public API | `https://api.coin.z.com/public` |
| Private API | `https://api.coin.z.com/private` |
| Public WebSocket | `wss://api.coin.z.com/ws/public` |
| Private WebSocket | `wss://api.coin.z.com/ws/private` |

現在のバージョン: `v1`

---

## 認証

### Public API
認証不要。

### Private API
以下の3つのHTTPヘッダが必要。

| ヘッダ名 | 内容 |
|----------|------|
| `API-KEY` | 会員ページで発行したAPIキー |
| `API-TIMESTAMP` | リクエスト時のUnixタイムスタンプ（ミリ秒） |
| `API-SIGN` | HMAC-SHA256で生成した署名 |

### 署名の生成方法

以下の文字列を連結し、APIシークレットキーを使ってHMAC-SHA256で署名する。

```
署名対象文字列 = タイムスタンプ + HTTPメソッド + リクエストパス + リクエストボディ
```

**Pythonサンプル:**

```python
import hashlib
import hmac
import time

api_key = "YOUR_API_KEY"
api_secret = "YOUR_API_SECRET"

timestamp = str(int(time.time() * 1000))
method = "GET"
path = "/v1/account/margin"
body = ""

text = timestamp + method + path + body
sign = hmac.new(
    api_secret.encode(),
    text.encode(),
    hashlib.sha256
).hexdigest()

headers = {
    "API-KEY": api_key,
    "API-TIMESTAMP": timestamp,
    "API-SIGN": sign,
}
```

---

## レート制限

先週の取引高に応じて上限が決定される。

| Tier | 先週の取引高 | 上限 |
|------|------------|------|
| Tier 1 | 10億円未満 | 20 req/s |
| Tier 2 | 10億円以上 | 30 req/s |

- WebSocket: 1回/秒/IP（subscribe/unsubscribe）

---

## レスポンス形式

```json
{
  "status": 0,
  "data": { ... },
  "responsetime": "2024-01-01T00:00:00.000Z"
}
```

| フィールド | 説明 |
|-----------|------|
| `status` | 0 = 正常、0以外 = エラー |
| `data` | レスポンスデータ |
| `responsetime` | レスポンス時刻（ISO 8601） |

---

## Public API エンドポイント

| 機能 | メソッド | パス |
|------|---------|------|
| 取引所ステータス取得 | GET | `/v1/status` |
| 最新レート取得 | GET | `/v1/ticker` |
| 板情報取得 | GET | `/v1/orderbooks` |
| 取引履歴取得 | GET | `/v1/trades` |
| KLine（四本値）取得 | GET | `/v1/klines` |
| 取引ルール取得 | GET | `/v1/symbols` |

---

## Private API エンドポイント

### 口座・資産

| 機能 | メソッド | パス |
|------|---------|------|
| 余力情報取得 | GET | `/v1/account/margin` |
| 資産残高取得 | GET | `/v1/account/assets` |
| 取引量取得 | GET | `/v1/account/tradingVolume` |

### 入出金

| 機能 | メソッド | パス |
|------|---------|------|
| 法定通貨入金履歴 | GET | `/v1/account/fiatDeposits` |
| 法定通貨出金履歴 | GET | `/v1/account/fiatWithdrawals` |
| 暗号資産入金履歴 | GET | `/v1/account/cryptoDeposits` |
| 暗号資産出金申請・履歴 | GET/POST | `/v1/account/cryptoWithdrawals` |

### 注文

| 機能 | メソッド | パス |
|------|---------|------|
| 注文発注 | POST | `/v1/order` |
| 注文変更 | POST | `/v1/order/changeOrder` |
| 注文キャンセル | POST | `/v1/order/cancelOrder` |
| 注文一括キャンセル | POST | `/v1/order/cancelBulkOrder` |
| 有効注文一覧取得 | GET | `/v1/activeOrders` |
| 注文履歴取得 | GET | `/v1/orders` |

### 建玉

| 機能 | メソッド | パス |
|------|---------|------|
| 建玉一覧取得 | GET | `/v1/openPositions` |
| 建玉サマリー取得 | GET | `/v1/positionSummary` |

### 約定

| 機能 | メソッド | パス |
|------|---------|------|
| 約定履歴取得 | GET | `/v1/latestExecutions` |
| 約定履歴取得（期間指定） | GET | `/v1/executions` |

---

## WebSocket API

### Public チャンネル

| チャンネル | 内容 |
|-----------|------|
| `ticker` | 最新レート配信 |
| `orderbooks` | 板情報更新配信 |
| `trades` | 取引履歴配信 |

### Private チャンネル

| チャンネル | 内容 |
|-----------|------|
| `executionEvents` | 約定通知 |
| `orderEvents` | 注文状態更新通知 |
| `positionEvents` | 建玉情報通知 |
| `positionSummaryEvents` | 建玉サマリー通知 |

---

## 対応銘柄

| シンボル | 説明 |
|---------|------|
| `BTC` | ビットコイン（現物） |
| `ETH` | イーサリアム（現物） |
| `BCH` | ビットコインキャッシュ（現物） |
| `LTC` | ライトコイン（現物） |
| `XRP` | リップル（現物） |
| `BTC_JPY` | ビットコイン（レバレッジ） |
| `ETH_JPY` | イーサリアム（レバレッジ） |
| `BCH_JPY` | ビットコインキャッシュ（レバレッジ） |
| `LTC_JPY` | ライトコイン（レバレッジ） |
| `XRP_JPY` | リップル（レバレッジ） |
