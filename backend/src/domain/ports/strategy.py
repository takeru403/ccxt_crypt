from typing import Protocol, runtime_checkable

from src.domain.enums.strategy import StrategyType
from src.domain.value_objects.signal_result import SignalResult
from src.domain.value_objects.strategy_context import StrategyContext


@runtime_checkable
class TradingStrategy(Protocol):
    """すべての取引戦略が実装すべきドメインポート。

    実装クラスは副作用なしの純粋計算のみ担う。
    DB アクセス・外部 API 呼び出しは UseCase 側で行い、
    結果を StrategyContext に詰めて渡す。

    新戦略を追加する手順:
      1. domain/strategies/ に新クラスを作成し本 Protocol を実装する
      2. usecase/strategy_registry.py に名前と実装を登録する
      以上のみで UseCase 側の変更は不要。
    """

    @property
    def strategy_type(self) -> StrategyType:
        """戦略の種別を返す。SignalResult に埋め込まれ、ログ・永続化で使う。"""
        ...

    def validate(self, context: StrategyContext) -> None:
        """compute() 実行前の事前チェック。

        不足データや不正なパラメータがあれば ValueError を送出する。
        UseCase は validate() → compute() の順で呼ぶ。
        """
        ...

    def compute(self, context: StrategyContext) -> SignalResult:
        """シグナルを計算して返す。

        validate() が通過していることを前提とする。
        副作用なし・例外なし（validate 済み前提）。
        """
        ...
