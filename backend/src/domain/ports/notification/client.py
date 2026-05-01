"""通知クライアントのポート定義。

infra 層の実装（Slack など）はこの Protocol を満たす必要がある。
UseCase はこのインターフェースにのみ依存し、具体的な通知先を知らない。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol


class NotificationLevel(StrEnum):
    INFO = "info"
    WARN = "warn"
    ERROR = "error"


class NotificationClient(Protocol):
    """通知を送信するクライアントのインターフェース。"""

    async def send(
        self,
        title: str,
        body: str,
        level: NotificationLevel = NotificationLevel.INFO,
    ) -> None:
        """通知を送信する。

        Args:
            title: 通知タイトル（太字で表示される）。
            body: 通知本文。
            level: 重要度 (info / warn / error)。
        """
        ...
