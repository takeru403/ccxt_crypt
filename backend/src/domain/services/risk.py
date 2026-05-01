"""リスク管理ドメインサービス。

外部依存なしの純粋計算のみ。UseCase 層から呼び出す。

提供する計算:
  - ポジションサイズ（残高 × max_position_pct ÷ 価格）
  - 損切り判定（エントリー価格から stop_loss_pct 以上の逆行）
  - 利確判定（エントリー価格から take_profit_pct 以上の順行）
  - 最大ドローダウン判定（初期資金から max_drawdown_pct 以上の下落）
"""

from __future__ import annotations

import math
from decimal import ROUND_DOWN, Decimal

from src.domain.enums.strategy import SignalDirection
from src.domain.value_objects.risk_config import RiskConfig


class RiskManager:
    """リスク管理の計算をまとめたドメインサービス。状態を持たない。"""

    # ------------------------------------------------------------------
    # ポジションサイジング
    # ------------------------------------------------------------------

    def calc_position_size(
        self,
        free_balance: Decimal,
        current_price: Decimal,
        config: RiskConfig,
        lot_size: Decimal | None = None,
    ) -> Decimal:
        """空き残高と設定から注文数量（基軸通貨）を算出する。

        Args:
            free_balance:  空き残高（例: USDT）。
            current_price: 現在価格（例: BTC/USDT なら BTC の価格）。
            config:        リスク設定。
            lot_size:      取引所のロットサイズ（精度）。None なら小数点以下 6 桁。

        Returns:
            注文数量。config.min_order_amount を下回る場合は 0 を返す。
        """
        if current_price <= 0 or free_balance <= 0:
            return Decimal("0")

        use_amount = free_balance * Decimal(str(config.max_position_pct))
        size = use_amount / current_price

        # ロットサイズに合わせて切り捨て
        step = lot_size if lot_size and lot_size > 0 else Decimal("0.000001")
        size = (size / step).to_integral_value(rounding=ROUND_DOWN) * step

        if size < config.min_order_amount:
            return Decimal("0")

        return size

    # ------------------------------------------------------------------
    # 損切り判定
    # ------------------------------------------------------------------

    def should_stop_loss(
        self,
        direction: SignalDirection,
        entry_price: Decimal,
        current_price: Decimal,
        config: RiskConfig,
    ) -> bool:
        """損切りラインを超えているかを判定する。

        stop_loss_pct が 0.0 の場合は常に False（無効）。

        Returns:
            True の場合は直ちにポジションをクローズすべき。
        """
        if config.stop_loss_pct <= 0.0 or entry_price <= 0:
            return False

        loss_pct = self._unrealized_pnl_pct(direction, entry_price, current_price)
        return loss_pct <= -Decimal(str(config.stop_loss_pct))

    # ------------------------------------------------------------------
    # 利確判定
    # ------------------------------------------------------------------

    def should_take_profit(
        self,
        direction: SignalDirection,
        entry_price: Decimal,
        current_price: Decimal,
        config: RiskConfig,
    ) -> bool:
        """利確ラインに達しているかを判定する。

        take_profit_pct が 0.0 の場合は常に False（無効）。

        Returns:
            True の場合は直ちにポジションをクローズすべき。
        """
        if config.take_profit_pct <= 0.0 or entry_price <= 0:
            return False

        gain_pct = self._unrealized_pnl_pct(direction, entry_price, current_price)
        return gain_pct >= Decimal(str(config.take_profit_pct))

    # ------------------------------------------------------------------
    # 最大ドローダウン判定
    # ------------------------------------------------------------------

    def exceeded_max_drawdown(
        self,
        initial_equity: Decimal,
        current_equity: Decimal,
        config: RiskConfig,
    ) -> bool:
        """ループ開始時からのドローダウンが許容値を超えているかを判定する。

        max_drawdown_pct が 0.0 の場合は常に False（無効）。

        Returns:
            True の場合はトレードループを停止すべき。
        """
        if config.max_drawdown_pct <= 0.0 or initial_equity <= 0:
            return False

        drawdown = (initial_equity - current_equity) / initial_equity
        return drawdown >= Decimal(str(config.max_drawdown_pct))

    def drawdown_pct(self, initial_equity: Decimal, current_equity: Decimal) -> Decimal:
        """現在のドローダウン率 (0〜1) を返す。initial_equity が 0 以下なら 0 を返す。"""
        if initial_equity <= 0:
            return Decimal("0")
        return (initial_equity - current_equity) / initial_equity

    def unrealized_pnl_pct(
        self,
        direction: SignalDirection,
        entry_price: Decimal,
        current_price: Decimal,
    ) -> Decimal:
        """未実現損益率を Decimal で返す (正=利益, 負=損失)。

        LONG: (current - entry) / entry
        SHORT: (entry - current) / entry
        """
        if entry_price <= 0:
            return Decimal("0")
        raw = (current_price - entry_price) / entry_price
        return raw if direction == SignalDirection.LONG else -raw

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _unrealized_pnl_pct(
        self,
        direction: SignalDirection,
        entry_price: Decimal,
        current_price: Decimal,
    ) -> Decimal:
        """should_stop_loss / should_take_profit 内部用。public の unrealized_pnl_pct に委譲。"""
        return self.unrealized_pnl_pct(direction, entry_price, current_price)
