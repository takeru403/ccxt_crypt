"""Slack Incoming Webhook による通知クライアント。

Slack の Incoming Webhook URL に HTTP POST することで通知を送信する。
WebSocket（Socket Mode）は不要 — 通知は一方向のみのため。

設定:
    環境変数 SLACK_WEBHOOK_URL に Incoming Webhook URL を設定する。
    空の場合は通知をスキップする（ローカル開発用）。

使用例:
    config = SlackConfig()
    notifier = SlackNotifier(config)
    await notifier.send("注文約定", "BTC/USDT BUY 0.001 @ 100,000 USDT", NotificationLevel.INFO)
"""

from __future__ import annotations

import logging

import aiohttp

from src.config.app_config import SlackConfig
from src.domain.ports.notification.client import NotificationClient, NotificationLevel

logger = logging.getLogger(__name__)

_LEVEL_EMOJI: dict[NotificationLevel, str] = {
    NotificationLevel.INFO: ":information_source:",
    NotificationLevel.WARN: ":warning:",
    NotificationLevel.ERROR: ":red_circle:",
}


class SlackNotifier:
    """Slack Incoming Webhook に通知を送るインフラ実装。

    NotificationClient Protocol を満たす。
    webhook_url が空の場合は何も送らず、ログだけ出す。
    """

    def __init__(self, config: SlackConfig) -> None:
        self._webhook_url = config.webhook_url
        self._timeout = aiohttp.ClientTimeout(total=config.timeout_seconds)

    async def send(
        self,
        title: str,
        body: str,
        level: NotificationLevel = NotificationLevel.INFO,
    ) -> None:
        if not self._webhook_url:
            logger.debug("Slack webhook URL not set — skipping notification: %s", title)
            return

        emoji = _LEVEL_EMOJI.get(level, "")
        text = f"{emoji} *{title}*\n{body}"

        try:
            async with (
                aiohttp.ClientSession(timeout=self._timeout) as session,
                session.post(self._webhook_url, json={"text": text}) as resp,
            ):
                if resp.status != 200:
                    body_text = await resp.text()
                    logger.warning("Slack webhook returned %d: %s", resp.status, body_text)
        except Exception:
            # 通知の失敗はメイン処理を止めない
            logger.exception("Failed to send Slack notification: %s", title)


# SlackNotifier は NotificationClient Protocol を満たすことを静的チェック用に明示
_: NotificationClient = SlackNotifier.__new__(SlackNotifier)  # type: ignore[assignment]
