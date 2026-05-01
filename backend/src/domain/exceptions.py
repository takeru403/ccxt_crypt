"""ドメイン例外。

ビジネスルール違反を表す例外クラス群。
汎用例外（ValueError, KeyError 等）の代わりにこれらを使うことで、
UseCase や CLI 層で意図を明確に捕捉できるようにする。
"""

from __future__ import annotations


class DomainError(Exception):
    """全ドメイン例外の基底クラス。"""


# ------------------------------------------------------------------
# 残高・数量
# ------------------------------------------------------------------


class InsufficientBalanceError(DomainError):
    """発注しようとした数量・金額に対して残高が不足している。"""

    def __init__(self, required: object, available: object, currency: str = "") -> None:
        suffix = f" ({currency})" if currency else ""
        super().__init__(f"残高不足{suffix}: 必要={required}, 利用可能={available}")
        self.required = required
        self.available = available
        self.currency = currency


# ------------------------------------------------------------------
# 注文
# ------------------------------------------------------------------


class OrderNotExecutableError(DomainError):
    """注文が実行可能な状態にない。"""

    def __init__(self, order_id: int | str, status: str) -> None:
        super().__init__(f"注文 {order_id} は実行できない状態です (status={status})")
        self.order_id = order_id
        self.status = status


# ------------------------------------------------------------------
# OHLCV / データ不足
# ------------------------------------------------------------------


class InsufficientOHLCVDataError(DomainError):
    """戦略計算に必要なローソク足データが不足している。"""

    def __init__(self, asset_id: int, required: int, actual: int) -> None:
        super().__init__(
            f"asset_id={asset_id} の OHLCV が不足しています (必要: {required} 本 / 実際: {actual} 本)"
        )
        self.asset_id = asset_id
        self.required = required
        self.actual = actual


# ------------------------------------------------------------------
# 戦略パラメータ
# ------------------------------------------------------------------


class InvalidStrategyParameterError(DomainError):
    """戦略パラメータが不正または欠落している。"""

    def __init__(self, param: str, reason: str = "") -> None:
        msg = f"戦略パラメータ '{param}' が不正です"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)
        self.param = param
        self.reason = reason


# ------------------------------------------------------------------
# ニュース
# ------------------------------------------------------------------


class NewsDeduplicationError(DomainError):
    """ニュースの重複排除処理中に想定外のエラーが発生した。"""


# ------------------------------------------------------------------
# アセット正規化
# ------------------------------------------------------------------


class AssetNormalizationError(DomainError):
    """アセットの数量・価格の正規化に失敗した。"""

    def __init__(self, symbol: str, reason: str = "") -> None:
        msg = f"アセット '{symbol}' の正規化に失敗しました"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)
        self.symbol = symbol
