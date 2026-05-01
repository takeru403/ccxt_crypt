"""RunBacktestUseCase — ウォークフォワード方式のバックテストを実行する。

処理フロー:
  1. 指定期間の OHLCV を DB から全件取得
  2. ローリングウィンドウを 1 ステップずつスライドしてシグナルを生成
  3. シグナル変化時に翌足オープンで仮想エントリー / エグジット
  4. BacktestResult を返す（DB への書き込みなし）

使い方:
    uc = RunBacktestUseCase(ohlcv_repo=..., registry=StrategyRegistry.build_default())
    result = await uc.run(RunBacktestInput(
        asset_id=1,
        strategy_name="lppls",
        timeframe="1d",
        start=datetime(2023, 1, 1, tzinfo=UTC),
        end=datetime(2023, 12, 31, tzinfo=UTC),
        window=252,
    ))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from src.domain.entity.trading.ohlcv import OHLCVEntity
from src.domain.enums.strategy import SignalDirection
from src.domain.ports.trading.repository import OHLCVRepository
from src.domain.value_objects.backtest_result import BacktestResult, BacktestTrade
from src.domain.value_objects.strategy_context import StrategyContext
from src.usecase.trading.strategy_registry import StrategyRegistry


@dataclass(frozen=True)
class RunBacktestInput:
    """RunBacktestUseCase への入力。"""

    asset_id: int
    strategy_name: str
    timeframe: str
    start: datetime
    end: datetime
    window: int = 252            # ローリングウィンドウ足数
    step: int = 1                # 何足ごとにシグナルを計算するか (LPPLS は重いので増やす)
    initial_capital: float = 10_000.0
    fee_rate: float = 0.001      # 片道フィー率 (0.1%)
    params: dict = field(default_factory=dict)


class RunBacktestUseCase:
    """ウォークフォワード方式でバックテストを実行する UseCase。

    DB への書き込みは行わない。戦略は compute() が副作用なしであることを前提とする。
    """

    def __init__(
        self,
        ohlcv_repo: OHLCVRepository,
        registry: StrategyRegistry,
    ) -> None:
        self._ohlcv_repo = ohlcv_repo
        self._registry = registry

    async def run(self, inp: RunBacktestInput) -> BacktestResult:
        # 1. OHLCV 取得
        candles = await self._ohlcv_repo.find(
            asset_id=inp.asset_id,
            timeframe=inp.timeframe,
            since=inp.start,
            until=inp.end,
        )

        result = BacktestResult(
            strategy_name=inp.strategy_name,
            asset_id=inp.asset_id,
            timeframe=inp.timeframe,
            start=inp.start,
            end=inp.end,
            initial_capital=inp.initial_capital,
            fee_rate=inp.fee_rate,
        )

        if len(candles) < inp.window + 1:
            return result  # データ不足: 空結果を返す

        strategy = self._registry.get(inp.strategy_name)

        # 2. ウォークフォワード シミュレーション
        equity = Decimal(str(inp.initial_capital))
        current_direction = SignalDirection.NEUTRAL
        entry_price: Decimal | None = None
        entry_ts: datetime | None = None

        result.equity_curve.append(equity)

        for i in range(inp.window, len(candles), inp.step):
            window_candles = candles[i - inp.window : i]
            current_candle = candles[i]
            current_price = current_candle.open.value

            # シグナル計算
            direction = self._compute_direction(
                strategy=strategy,
                window_candles=window_candles,
                current_candle=current_candle,
                asset_id=inp.asset_id,
                params=inp.params,
            )

            # ポジション変化時の処理
            if direction != current_direction:
                # 既存ポジションのクローズ
                if current_direction != SignalDirection.NEUTRAL and entry_price is not None:
                    exit_price = current_price
                    pnl = _calc_pnl(current_direction, entry_price, exit_price, inp.fee_rate)
                    equity *= 1 + pnl
                    result.trades.append(
                        BacktestTrade(
                            entry_ts=entry_ts,  # type: ignore[arg-type]
                            exit_ts=current_candle.ts,
                            direction=current_direction,
                            entry_price=float(entry_price),
                            exit_price=float(exit_price),
                            pnl_pct=float(pnl),
                        )
                    )

                # 新規ポジションのエントリー
                current_direction = direction
                if direction != SignalDirection.NEUTRAL:
                    entry_price = current_price
                    entry_ts = current_candle.ts
                else:
                    entry_price = None
                    entry_ts = None

            result.equity_curve.append(equity)

        # 3. 期末に残ポジションを強制クローズ
        if current_direction != SignalDirection.NEUTRAL and entry_price is not None:
            last = candles[-1]
            exit_price = last.close.value
            pnl = _calc_pnl(current_direction, entry_price, exit_price, inp.fee_rate)
            equity *= 1 + pnl
            result.trades.append(
                BacktestTrade(
                    entry_ts=entry_ts,  # type: ignore[arg-type]
                    exit_ts=last.ts,
                    direction=current_direction,
                    entry_price=float(entry_price),
                    exit_price=float(exit_price),
                    pnl_pct=float(pnl),
                )
            )
            result.equity_curve.append(equity)

        return result

    # ------------------------------------------------------------------

    def _compute_direction(
        self,
        strategy,
        window_candles: list[OHLCVEntity],
        current_candle: OHLCVEntity,
        asset_id: int,
        params: dict,
    ) -> SignalDirection:
        """StrategyContext を組み立ててシグナルを取得する。エラー時は NEUTRAL。"""
        merged_params = {"asset_ids": [asset_id], **params}
        context = StrategyContext(
            reference_date=current_candle.ts.date(),
            ohlcv_by_asset={asset_id: window_candles},
            params=merged_params,
        )
        try:
            strategy.validate(context)
            result = strategy.compute(context)
            # asset_id に対応するシグナルを取得
            for sig in result.signals:
                if sig.asset_id == asset_id:
                    return sig.direction
        except Exception:
            pass
        return SignalDirection.NEUTRAL


# ------------------------------------------------------------------
# Private helpers
# ------------------------------------------------------------------


def _calc_pnl(direction: SignalDirection, entry: Decimal, exit_: Decimal, fee_rate: float) -> Decimal:
    """フィー込み損益率を計算する。LONG/SHORT 対応。"""
    gross = (exit_ - entry) / entry if direction == SignalDirection.LONG else (entry - exit_) / entry
    return gross - Decimal(str(2 * fee_rate))  # 往復フィー
