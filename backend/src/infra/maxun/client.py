"""MaxunClient: Maxun REST API の非同期 HTTP クライアント。

Maxun は Node.js 製のスクレイパーサービスで、REST API (http://<host>:<port>/api/sdk)
を通じてロボットの登録・実行・結果取得を行う。

MAXUN_BASE_URL 環境変数でホスト・ポートを差し替え可能にしている。
例:
    ローカル開発:  http://localhost:8080
    Docker Compose: http://maxun:8080
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from src.config.app_config import MaxunConfig


class MaxunApiError(Exception):
    """Maxun API が 2xx 以外を返した場合の例外。"""

    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"Maxun API error {status}: {body}")
        self.status = status
        self.body = body


class MaxunClient:
    """Maxun REST API の非同期クライアント。

    コンテキストマネージャとして使うことで aiohttp セッションを適切に開閉する。

    使用例:
        async with MaxunClient(config) as client:
            robot = await client.create_robot(name="CoinDesk", target_url="https://coindesk.com/markets")
            result = await client.execute_robot(robot["id"])
    """

    def __init__(self, config: MaxunConfig) -> None:
        self._config = config
        self._base = config.base_url.rstrip("/") + "/api/sdk"
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> MaxunClient:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._config.api_key:
            headers["x-api-key"] = self._config.api_key
        self._session = aiohttp.ClientSession(
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=self._config.timeout_seconds),
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    def _s(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise RuntimeError("MaxunClient must be used as an async context manager")
        return self._session

    async def _get(self, path: str) -> Any:
        async with self._s().get(f"{self._base}{path}") as resp:
            body = await resp.text()
            if resp.status >= 400:
                raise MaxunApiError(resp.status, body)
            return await resp.json()

    async def _post(self, path: str, payload: dict | None = None) -> Any:
        async with self._s().post(f"{self._base}{path}", json=payload or {}) as resp:
            body = await resp.text()
            if resp.status >= 400:
                raise MaxunApiError(resp.status, body)
            return await resp.json()

    async def _put(self, path: str, payload: dict) -> Any:
        async with self._s().put(f"{self._base}{path}", json=payload) as resp:
            body = await resp.text()
            if resp.status >= 400:
                raise MaxunApiError(resp.status, body)
            return await resp.json()

    # ------------------------------------------------------------------
    # ロボット管理
    # ------------------------------------------------------------------

    async def create_robot(
        self,
        name: str,
        target_url: str,
        field_mapping: dict | None = None,
    ) -> dict:
        """スクレイプ型ロボットを作成して robot dict を返す。

        field_mapping は Maxun の scrape アクションで抽出するフィールド定義。
        例: {"title": "h1.title", "url": "a.article-link", "summary": "p.lead"}

        Returns:
            Maxun が返すロボットオブジェクト（id, name, meta などを含む）。
        """
        # Maxun の Scrape ロボット用ワークフロー
        # where: ターゲット URL に遷移、what: scrape アクションでフィールド抽出
        selectors = field_mapping or {}
        workflow = [
            {
                "where": {"url": target_url},
                "what": [
                    {
                        "action": "scrape",
                        "args": [selectors],
                    }
                ],
            }
        ]
        payload = {
            "meta": {
                "name": name,
                "type": "scrape",
                "url": target_url,
                "formats": ["markdown"],
            },
            "workflow": workflow,
        }
        resp = await self._post("/robots", payload)
        return resp.get("data", resp)

    async def get_robot(self, robot_id: str) -> dict:
        """ロボット情報を取得する。"""
        resp = await self._get(f"/robots/{robot_id}")
        return resp.get("data", resp)

    async def list_robots(self) -> list[dict]:
        """全ロボットのリストを返す。"""
        resp = await self._get("/robots")
        return resp.get("data", resp)

    async def execute_robot(self, robot_id: str) -> dict:
        """ロボットを同期実行して結果を返す。

        Maxun はロボットが完了するまでブロックする（最大 timeout_seconds）。

        Returns:
            実行結果の data フィールド。
            {
                "runId": "...",
                "status": "success",
                "data": {
                    "textData": {},
                    "listData": [...],
                    "markdown": "...",
                    "html": "...",
                    "text": "...",
                    "promptResult": null
                }
            }
        """
        resp = await self._post(f"/robots/{robot_id}/execute")
        # レスポンス構造: { "data": { "runId": ..., "status": ..., "data": { ... } } }
        return resp.get("data", resp)

    async def execute_robot_async(self, robot_id: str) -> str:
        """ロボットを非同期実行して run_id を返す。

        完了を待たずに即座に返す。ポーリングは get_run_status で行う。
        """
        resp = await self._post(f"/robots/{robot_id}/execute")
        data = resp.get("data", resp)
        return data.get("runId", "")

    async def get_run_status(self, robot_id: str, run_id: str) -> dict:
        """実行結果を取得する。status が 'success' または 'failed' になるまでポーリングする。"""
        resp = await self._get(f"/robots/{robot_id}/runs/{run_id}")
        return resp.get("data", resp)

    async def wait_for_run(self, robot_id: str, run_id: str, poll_interval: float = 5.0) -> dict:
        """run が完了するまでポーリングして結果を返す。

        Args:
            robot_id: ロボットID。
            run_id: 実行ID。
            poll_interval: ポーリング間隔（秒）。

        Returns:
            完了した run の結果 dict。

        Raises:
            MaxunApiError: run が 'failed' ステータスで終了した場合。
        """
        while True:
            run = await self.get_run_status(robot_id, run_id)
            status = run.get("status", "")
            if status == "success":
                return run
            if status == "failed":
                raise MaxunApiError(500, f"Robot run failed: {run.get('error', 'unknown')}")
            await asyncio.sleep(poll_interval)

    async def health(self) -> bool:
        """Maxun サービスが起動しているか確認する。"""
        try:
            await self._get("/status")
            return True
        except Exception:
            return False
