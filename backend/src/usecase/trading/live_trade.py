"""ライブトレーディングループ。

RunLiveUseCase が定期的に以下を繰り返す:
  1. OHLCV を取引所から同期（差分取得）
  2. 未約定注文の状態をポーリングして DB を更新
  3. リスク管理チェック（損切り・利確・最大DD）
  4. 戦略を実行して SignalDirection を取得
  5. 現在ポジションとシグナルを比較してアクションを決定
  6. 必要に応じて注文発行（クローズ → 新規エントリー）

Ctrl+C（KeyboardInterrupt）で graceful stop する。
エラーが発生した場合は次のイテレーションまでスキップし、ループは継続する。
ただし最大ドローダウン超過は致命的フラグとして扱い、ループを停止する。

使い方:
    config = LiveTradeConfig(
        account_id=1,
        asset_id=1,
        symbol="BTC/USDT",
        quote_currency="USDT",
        strategy_name="ensemble",
        timeframe="1h",
        window=200,
        interval_sec=3600,
        risk=RiskConfig(
            max_position_pct=0.1,
            stop_loss_pct=0.02,
            take_profit_pct=0.04,
            max_drawdown_pct=0.15,
        ),
    )
    uc = RunLiveUseCase(
        ccxt_client=client,
        ohlcv_repo=ohlcv_repo,
        order_repo=order_repo,
        balance_repo=balance_repo,
        registry=StrategyRegistry.build_default(),
    )
    await uc.run(config)
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.domain.enums.strategy import SignalDirection
from src.domain.enums.trading import OrderSide, OrderStatus, OrderType
from src.domain.ports.notification.client import NotificationClient, NotificationLevel
from src.domain.ports.trading.repository import BalanceRepository, OHLCVRepository, OrderRepository
from src.domain.services.risk import RiskManager
from src.domain.value_objects.risk_config import RiskConfig
from src.domain.value_objects.strategy_context import StrategyContext
from src.infra.crypt.ccxt_client import CcxtClient
from src.usecase.trading.place_order import (
    CancelOrderInput,
    CancelOrderUseCase,
    PlaceOrderInput,
    PlaceOrderUseCase,
    PollOrderInput,
    PollOrderUseCase,
)
from src.usecase.trading.strategy_registry import StrategyRegistry
from src.usecase.trading.sync_ohlcv import SyncOHLCVUseCase, _tf_to_ms

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# 設定
# ------------------------------------------------------------------


@dataclass(frozen=True)
class LiveTradeConfig:
    """RunLiveUseCase の設定。"""

    account_id: int
    asset_id: int
    symbol: str                          # 例: "BTC/USDT"
    quote_currency: str                  # 残高参照用の通貨 (例: "USDT")
    strategy_name: str                   # StrategyRegistry に登録された名前
    timeframe: str                       # 例: "1h"
    window: int = 200                    # 戦略に渡すローリングウィンドウ足数
    interval_sec: float = 3600.0         # ループ間隔(秒)。1h足なら 3600 が目安
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy_params: dict = field(default_factory=dict)  # 戦略固有パラメータ


# ------------------------------------------------------------------
# ループ内部状態（可変）
# ------------------------------------------------------------------


@dataclass
class _LoopState:
    """1 ループ実行中の状態を保持する内部オブジェクト。"""

    current_direction: SignalDirection = SignalDirection.NEUTRAL
    open_order_id: str | None = None     # 取引所の未約定注文 ID
    entry_price: Decimal | None = None   # 現在ポジションのエントリー価格
    initial_equity: Decimal | None = None  # ループ開始時の残高（DD監視用）
    stop: bool = False                   # True になったらループを終了する


# ------------------------------------------------------------------
# メインユースケース
# ------------------------------------------------------------------


class RunLiveUseCase:
    """定期実行でシグナルを計算し、リスク管理しながら自動注文するライブトレーディングループ。

    ポジション状態はメモリ上の _LoopState で管理する。
    """

    def __init__(
        self,
        ccxt_client: CcxtClient,
        ohlcv_repo: OHLCVRepository,
        order_repo: OrderRepository,
        balance_repo: BalanceRepository,
        registry: StrategyRegistry,
        notifier: NotificationClient | None = None,
    ) -> None:
        self._client = ccxt_client
        self._ohlcv_repo = ohlcv_repo
        self._order_repo = order_repo
        self._balance_repo = balance_repo
        self._registry = registry
        self._notifier = notifier
        self._risk = RiskManager()

        self._sync_uc = SyncOHLCVUseCase(ccxt_client=ccxt_client, ohlcv_repo=ohlcv_repo)
        self._place_uc = PlaceOrderUseCase(ccxt_client=ccxt_client, order_repo=order_repo, notifier=notifier)
        self._poll_uc = PollOrderUseCase(ccxt_client=ccxt_client, order_repo=order_repo)
        self._cancel_uc = CancelOrderUseCase(ccxt_client=ccxt_client, order_repo=order_repo, notifier=notifier)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(self, config: LiveTradeConfig) -> None:
        """Ctrl+C が押されるまでループを繰り返す。"""
        state = _LoopState()

        # 初期資金を記録（最大ドローダウン監視の基準）
        state.initial_equity = await self._fetch_free_balance(config)
        logger.info(
            "ライブトレーディング開始: symbol=%s strategy=%s timeframe=%s interval=%ss initial_equity=%s%s",
            config.symbol,
            config.strategy_name,
            config.timeframe,
            config.interval_sec,
            state.initial_equity,
            config.quote_currency,
        )

        try:
            while not state.stop:
                iteration_start = datetime.now(tz=UTC)
                logger.info("--- イテレーション開始: %s ---", iteration_start.isoformat())

                try:
                    await self._one_iteration(config, state)
                except Exception as exc:
                    logger.error("イテレーション中にエラー (継続): %s", exc, exc_info=True)

                if state.stop:
                    break

                elapsed = (datetime.now(tz=UTC) - iteration_start).total_seconds()
                sleep_sec = max(0.0, config.interval_sec - elapsed)
                logger.info("次のイテレーションまで %.1f 秒待機", sleep_sec)
                await asyncio.sleep(sleep_sec)

        except KeyboardInterrupt:
            logger.info("Ctrl+C を検知。ライブトレーディングを停止します。")

        await self._graceful_stop(config, state)

    # ------------------------------------------------------------------
    # 1 イテレーション
    # ------------------------------------------------------------------

    async def _one_iteration(self, config: LiveTradeConfig, state: _LoopState) -> None:
        # Step 1: OHLCV 同期
        saved = await self._sync_uc.run(
            asset_id=config.asset_id,
            symbol=config.symbol,
            timeframe=config.timeframe,
            limit=config.window + 10,
        )
        logger.info("OHLCV 同期完了: %d 本保存", saved)

        # Step 2: 未約定注文のポーリング
        if state.open_order_id:
            await self._poll_open_order(config, state)

        # Step 3: 最新価格を取得
        current_price = await self._latest_price(config)
        if current_price is None:
            logger.warning("最新価格を取得できませんでした。スキップします。")
            return

        # Step 4: リスク管理チェック（ポジション保有中のみ）
        if state.current_direction != SignalDirection.NEUTRAL and state.entry_price is not None:
            forced_close = self._check_risk_exit(config, state, current_price)
            if forced_close:
                await self._force_close(config, state, reason=forced_close)
                return

        # Step 5: 最大ドローダウン判定
        current_equity = await self._fetch_free_balance(config)
        if state.initial_equity and self._risk.exceeded_max_drawdown(
            state.initial_equity, current_equity, config.risk
        ):
            dd_pct = self._risk.drawdown_pct(state.initial_equity, current_equity) * 100
            msg = f"最大ドローダウン超過 ({dd_pct:.1f}% >= {config.risk.max_drawdown_pct * 100:.1f}%). ループを停止します。"
            logger.error(msg)
            await self._notify(msg, NotificationLevel.ERROR)
            state.stop = True
            return

        # Step 6: 戦略実行 → シグナル取得
        signal = await self._compute_signal(config)
        logger.info("シグナル: %s", signal.value)

        # Step 7: 現在ポジションとの差分を解消
        await self._reconcile(config, state, signal, current_price)

    # ------------------------------------------------------------------
    # リスクチェック（損切り・利確）
    # ------------------------------------------------------------------

    def _check_risk_exit(
        self,
        config: LiveTradeConfig,
        state: _LoopState,
        current_price: Decimal,
    ) -> str | None:
        """損切り・利確のいずれかが発動する場合はその理由文字列を返す。発動しない場合は None。"""
        assert state.entry_price is not None

        if self._risk.should_stop_loss(state.current_direction, state.entry_price, current_price, config.risk):
            pnl = self._risk.unrealized_pnl_pct(state.current_direction, state.entry_price, current_price) * 100
            return f"損切り発動 (entry={state.entry_price} current={current_price} pnl={pnl:+.2f}%)"

        if self._risk.should_take_profit(state.current_direction, state.entry_price, current_price, config.risk):
            pnl = self._risk.unrealized_pnl_pct(state.current_direction, state.entry_price, current_price) * 100
            return f"利確発動 (entry={state.entry_price} current={current_price} pnl={pnl:+.2f}%)"

        return None

    async def _force_close(
        self,
        config: LiveTradeConfig,
        state: _LoopState,
        reason: str,
    ) -> None:
        """損切り・利確によるポジション強制クローズ。"""
        logger.info("強制クローズ: %s", reason)
        await self._notify(f"強制クローズ: {config.symbol}\n{reason}", NotificationLevel.WARN)
        # NEUTRAL へ強制遷移（クローズ注文を発行）
        await self._reconcile(config, state, SignalDirection.NEUTRAL, current_price=None)

    # ------------------------------------------------------------------
    # シグナル計算
    # ------------------------------------------------------------------

    async def _compute_signal(self, config: LiveTradeConfig) -> SignalDirection:
        """DB から直近 window 本の OHLCV を取得して戦略を実行する。"""
        tf_ms = _tf_to_ms(config.timeframe)
        since = datetime.now(tz=UTC) - timedelta(milliseconds=tf_ms * (config.window + 10))

        candles = await self._ohlcv_repo.find(
            asset_id=config.asset_id,
            timeframe=config.timeframe,
            since=since,
        )
        candles = candles[-config.window:]

        if len(candles) < config.window:
            logger.warning("OHLCV 不足 (%d / %d 本). NEUTRAL を返します。", len(candles), config.window)
            return SignalDirection.NEUTRAL

        strategy = self._registry.get(config.strategy_name)
        params = {
            "asset_ids": [config.asset_id],
            "window_days": config.window,
            **config.strategy_params,
        }
        context = StrategyContext(
            reference_date=datetime.now(tz=UTC).date(),
            ohlcv_by_asset={config.asset_id: candles},
            params=params,
        )

        try:
            strategy.validate(context)
            result = strategy.compute(context)
        except Exception as exc:
            logger.warning("戦略実行エラー: %s. NEUTRAL を返します。", exc)
            return SignalDirection.NEUTRAL

        for sig in result.signals:
            if sig.asset_id == config.asset_id:
                return sig.direction

        return SignalDirection.NEUTRAL

    # ------------------------------------------------------------------
    # ポジション調整（reconcile）
    # ------------------------------------------------------------------

    async def _reconcile(
        self,
        config: LiveTradeConfig,
        state: _LoopState,
        new_direction: SignalDirection,
        current_price: Decimal | None,
    ) -> None:
        """シグナルと現在ポジションを比較し、必要なら注文を発行する。"""
        if new_direction == state.current_direction:
            logger.info("シグナル変化なし (%s). アクションなし。", state.current_direction.value)
            return

        logger.info("シグナル変化: %s → %s", state.current_direction.value, new_direction.value)

        # 既存ポジションをクローズ
        if state.current_direction != SignalDirection.NEUTRAL:
            close_side = OrderSide.SELL if state.current_direction == SignalDirection.LONG else OrderSide.BUY
            close_amount = await self._resolve_amount(config, current_price)
            close_order = await self._place_uc.run(
                PlaceOrderInput(
                    account_id=config.account_id,
                    asset_id=config.asset_id,
                    symbol=config.symbol,
                    side=close_side,
                    order_type=OrderType.MARKET,
                    amount=close_amount,
                )
            )
            logger.info("クローズ注文発行: side=%s id=%s", close_side.value, close_order.exchange_order_id)
            state.open_order_id = close_order.exchange_order_id
            state.entry_price = None

        # 新規エントリー
        if new_direction != SignalDirection.NEUTRAL:
            entry_side = OrderSide.BUY if new_direction == SignalDirection.LONG else OrderSide.SELL
            entry_amount = await self._resolve_amount(config, current_price)
            if entry_amount == Decimal("0"):
                logger.warning("ポジションサイズが最小数量を下回るためエントリーをスキップします。")
                state.current_direction = SignalDirection.NEUTRAL
                return

            entry_order = await self._place_uc.run(
                PlaceOrderInput(
                    account_id=config.account_id,
                    asset_id=config.asset_id,
                    symbol=config.symbol,
                    side=entry_side,
                    order_type=OrderType.MARKET,
                    amount=entry_amount,
                )
            )
            logger.info("エントリー注文発行: side=%s id=%s amount=%s", entry_side.value, entry_order.exchange_order_id, entry_amount)
            state.open_order_id = entry_order.exchange_order_id
            state.entry_price = current_price  # 損切り・利確の基準価格

        state.current_direction = new_direction

    # ------------------------------------------------------------------
    # ポジションサイジング
    # ------------------------------------------------------------------

    async def _resolve_amount(
        self,
        config: LiveTradeConfig,
        current_price: Decimal | None,
    ) -> Decimal:
        """リスク設定に基づいて注文数量を決定する。

        current_price が None の場合（強制クローズ時）は設定上の最小数量を返す。
        """
        if current_price is None or current_price <= 0:
            return config.risk.min_order_amount

        free_balance = await self._fetch_free_balance(config)
        size = self._risk.calc_position_size(
            free_balance=free_balance,
            current_price=current_price,
            config=config.risk,
        )
        return size if size > 0 else config.risk.min_order_amount

    # ------------------------------------------------------------------
    # 残高取得
    # ------------------------------------------------------------------

    async def _fetch_free_balance(self, config: LiveTradeConfig) -> Decimal:
        """DB から quote_currency の空き残高を返す。レコードがない場合は 0。"""
        balances = await self._balance_repo.find_latest(account_id=config.account_id)
        for b in balances:
            if b.currency.value == config.quote_currency:
                return b.free.value
        return Decimal("0")

    # ------------------------------------------------------------------
    # 最新価格取得
    # ------------------------------------------------------------------

    async def _latest_price(self, config: LiveTradeConfig) -> Decimal | None:
        """DB の最新 OHLCV クローズ価格を返す。"""
        tf_ms = _tf_to_ms(config.timeframe)
        since = datetime.now(tz=UTC) - timedelta(milliseconds=tf_ms * 2)
        candles = await self._ohlcv_repo.find(
            asset_id=config.asset_id,
            timeframe=config.timeframe,
            since=since,
        )
        if not candles:
            return None
        return candles[-1].close.value

    # ------------------------------------------------------------------
    # 未約定注文ポーリング
    # ------------------------------------------------------------------

    async def _poll_open_order(self, config: LiveTradeConfig, state: _LoopState) -> None:
        """前回発行した注文の状態を取引所に問い合わせて DB を更新する。"""
        assert state.open_order_id is not None
        try:
            updated = await self._poll_uc.run(
                PollOrderInput(exchange_order_id=state.open_order_id, symbol=config.symbol)
            )
            logger.info(
                "注文ポーリング: id=%s status=%s filled=%s",
                state.open_order_id,
                updated.status.value,
                updated.filled_amount.value,
            )
            if updated.status in (OrderStatus.CLOSED, OrderStatus.CANCELED, OrderStatus.EXPIRED):
                state.open_order_id = None
        except Exception as exc:
            logger.warning("注文ポーリング失敗: %s", exc)

    # ------------------------------------------------------------------
    # 通知ヘルパー
    # ------------------------------------------------------------------

    async def _notify(self, message: str, level: NotificationLevel = NotificationLevel.INFO) -> None:
        if self._notifier:
            try:
                await self._notifier.send(title="LiveTrade", body=message, level=level)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Graceful stop
    # ------------------------------------------------------------------

    async def _graceful_stop(self, config: LiveTradeConfig, state: _LoopState) -> None:
        """停止時に未約定注文があればキャンセルする。"""
        if state.open_order_id is None:
            logger.info("未約定注文なし。停止完了。")
            return

        logger.info("未約定注文をキャンセルします: %s", state.open_order_id)
        try:
            await self._cancel_uc.run(
                CancelOrderInput(exchange_order_id=state.open_order_id, symbol=config.symbol)
            )
            logger.info("キャンセル完了。")
        except Exception as exc:
            logger.error("キャンセル失敗: %s", exc)
