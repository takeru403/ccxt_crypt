from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums.trading import RunStatus


class StrategyEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="戦略定義の内部ID。")
    name: str = Field(description="戦略の識別名（例: 'sma_cross_btc'）。ログ・アラートでの戦略特定に使う。")
    description: str | None = Field(description="戦略の概要説明。")
    params: dict | None = Field(
        description="戦略クラスに渡すハイパーパラメータ（例: 移動平均の期間・ロットサイズの割合）。戦略ロジックの挙動を外部から制御する。"
    )

    @classmethod
    def from_orm(cls, obj: object) -> StrategyEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            name=obj.name,  # type: ignore[attr-defined]
            description=obj.description,  # type: ignore[attr-defined]
            params=obj.params,  # type: ignore[attr-defined]
        )


class StrategyRunEntity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="戦略実行セッションの内部ID。")
    strategy_id: int = Field(description="実行した戦略定義のID。")
    account_id: int = Field(description="戦略を動かすアカウントのID。")
    asset_id: int = Field(description="戦略が対象とするアセットのID。")
    status: RunStatus = Field(
        description="実行状態。重複起動防止や、停止時に紐付く未約定注文を一括キャンセルするトリガーとして参照する。"
    )
    params_snapshot: dict | None = Field(
        description="起動時点のパラメータのスナップショット。StrategyEntity.params が後から変更されても再現性を保ち、バックテストや事後分析で正確な条件を復元できる。"
    )
    started_at: datetime = Field(description="セッション開始時刻。稼働時間の集計やパフォーマンス評価の期間特定に使う。")
    stopped_at: datetime | None = Field(
        description="セッション終了時刻。稼働時間の集計やパフォーマンス評価の期間特定に使う。"
    )
    error_msg: str | None = Field(description="エラー停止時の原因メッセージ。アラート通知やデバッグ時に参照する。")

    @classmethod
    def from_orm(cls, obj: object) -> StrategyRunEntity:
        return cls(
            id=obj.id,  # type: ignore[attr-defined]
            strategy_id=obj.strategy_id,  # type: ignore[attr-defined]
            account_id=obj.account_id,  # type: ignore[attr-defined]
            asset_id=obj.asset_id,  # type: ignore[attr-defined]
            status=obj.status,  # type: ignore[attr-defined]
            params_snapshot=obj.params_snapshot,  # type: ignore[attr-defined]
            started_at=obj.started_at,  # type: ignore[attr-defined]
            stopped_at=obj.stopped_at,  # type: ignore[attr-defined]
            error_msg=obj.error_msg,  # type: ignore[attr-defined]
        )
