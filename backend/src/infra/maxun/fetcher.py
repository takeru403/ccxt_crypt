"""MaxunNewsFetcher: Maxun REST API を使ってニュースを取得する NewsFetcher 実装。

一つの MaxunNewsFetcher インスタンスが一つのスクレイパー設定（scraper_config）に対応する。
SyncNewsUseCase が active な scraper_configs を走査して各 Fetcher を生成・実行する。

Maxun のスクレイプ結果（markdown / textData）から RawNewsItem のリストを構築する。
フィールドマッピングは scraper_config.field_mapping で設定ファイルなしに変更できる。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from src.domain.entity.news import RawNewsItem
from src.domain.entity.news.source import ScraperConfigEntity
from src.domain.enums.news import ContentType, FetchMethod, ImportanceLevel, MarketScope
from src.domain.value_objects.url import Url

from .client import MaxunClient

# 仮想通貨関連キーワード（本文からのシンボル抽出に使う）
_CRYPTO_SYMBOLS = re.compile(
    r"\b(BTC|ETH|XRP|SOL|ADA|DOGE|AVAX|DOT|LINK|MATIC|UNI|LTC|BCH|ATOM|NEAR|FTM|ARB|OP)\b",
    re.IGNORECASE,
)


class MaxunNewsFetcher:
    """Maxun ロボットを実行して RawNewsItem のリストを返す NewsFetcher 実装。

    domain 層の NewsFetcher Protocol に適合するため、
    このクラスは Protocol の型チェックなしに duck typing で動作する。
    """

    def __init__(self, client: MaxunClient, config: ScraperConfigEntity) -> None:
        self._client = client
        self._config = config

    async def fetch(self, symbols: list[str] | None = None) -> list[RawNewsItem]:
        """Maxun ロボットを実行してニュース記事のリストを返す。

        Args:
            symbols: 絞り込む銘柄シンボル。None の場合は全記事。
                     取得後に本文・タイトルをキーワードマッチして絞り込む。

        Returns:
            RawNewsItem のリスト。解析できなかった記事はスキップされる。
        """
        if not self._config.robot_id:
            # ロボット未登録の場合はスキップ（register-scraper コマンドで登録する）
            return []

        result = await self._client.execute_robot(self._config.robot_id)
        items = self._parse_result(result)

        if symbols:
            upper_symbols = [s.upper() for s in symbols]
            items = [i for i in items if self._matches_symbols(i, upper_symbols)]

        return items

    # ------------------------------------------------------------------
    # パース処理
    # ------------------------------------------------------------------

    def _parse_result(self, result: dict) -> list[RawNewsItem]:
        """Maxun の実行結果を RawNewsItem のリストに変換する。

        execute_robot の返り値構造:
        {
            "runId": "...",
            "status": "success",
            "data": {
                "textData": {},       # scrapeSchema（単一記事のフィールドマップ）
                "listData": [...],    # 複数記事の構造化リスト
                "markdown": "...",
                "html": "...",
                "text": "...",
                "promptResult": null
            }
        }
        listData が存在する場合は構造化データとして優先的に扱う。
        """
        items: list[RawNewsItem] = []
        mapping = self._config.field_mapping

        # レスポンスの data.data に実データが入っている
        inner = result.get("data", result)

        # listData: Maxun が複数記事を構造化して返す場合
        list_data: list[dict] = inner.get("listData", [])
        if list_data:
            for entry in list_data:
                item = self._entry_to_raw_news_item(entry, mapping, result)
                if item is not None:
                    items.append(item)
            return items

        # textData: 単一記事のフィールドマップ
        text_data: dict = inner.get("textData", {})
        if text_data:
            item = self._entry_to_raw_news_item(text_data, mapping, result)
            if item is not None:
                items.append(item)
            return items

        # markdown: ページ全体を markdown 変換した場合（scrapeタイプ・セレクター未設定時）
        # "## 記事タイトル\n本文\nBy 著者 X hours ago" の繰り返し構造をパースする
        markdown: str = inner.get("markdown", "")
        if markdown:
            items = self._parse_markdown(markdown, result)

        return items

    def _entry_to_raw_news_item(
        self,
        entry: dict,
        mapping: dict,
        raw_result: dict,
    ) -> RawNewsItem | None:
        """1件分のエントリを RawNewsItem に変換する。

        mapping (field_mapping) でフィールド名の差し替えが可能:
        例: {"title": "headline", "url": "link", "summary": "description"}
        """
        # フィールド名の解決（mapping があれば差し替え、なければデフォルト）
        title_key = mapping.get("title", "title")
        url_key = mapping.get("url", "url")
        summary_key = mapping.get("summary", "summary")
        published_at_key = mapping.get("published_at", "published_at")
        external_id_key = mapping.get("external_id", "id")

        title = entry.get(title_key, "").strip()
        url_raw = entry.get(url_key, "").strip()

        # title または url がなければスキップ
        if not title or not url_raw:
            return None

        # URL の補完（相対 URL の場合は base_url を付与）
        if url_raw.startswith("/"):
            url_raw = self._config.target_url.rstrip("/") + url_raw
        elif not url_raw.startswith("http"):
            return None

        try:
            url = Url(value=url_raw)
        except Exception:
            return None

        summary = entry.get(summary_key, "") or None
        external_id = entry.get(external_id_key) or None
        if external_id is not None:
            external_id = str(external_id)

        # 公開日時のパース（フォーマットが様々なため try/except で吸収）
        source_published_at: datetime | None = None
        raw_ts = entry.get(published_at_key)
        if raw_ts:
            try:
                source_published_at = datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
            except Exception:
                pass

        # シンボル抽出（title + summary からキーワードマッチ）
        text_for_symbols = f"{title} {summary or ''}"
        symbols = list({m.upper() for m in _CRYPTO_SYMBOLS.findall(text_for_symbols)})

        # raw_payload には元の entry と実行結果メタを保持
        raw_payload: dict = {
            "entry": entry,
            "robot_id": self._config.robot_id,
            "source_name": self._config.source_name,
            "scraped_at": datetime.now(tz=UTC).isoformat(),
            "run_meta": {
                "status": raw_result.get("status"),
                "runId": raw_result.get("runId"),
            },
        }

        return RawNewsItem(
            source_name=self._config.source_name,
            fetch_method=FetchMethod.MAXUN,
            external_id=external_id,
            title=title,
            summary=summary,
            url=url,
            source_published_at=source_published_at,
            language="en",
            content_type=ContentType.ARTICLE,
            market_scope=MarketScope.SINGLE_ASSET,
            symbols=symbols,
            importance_hint=ImportanceLevel.NORMAL,
            raw_payload=raw_payload,
        )

    def _parse_markdown(self, markdown: str, raw_result: dict) -> list[RawNewsItem]:
        """markdown テキストから記事を抽出して RawNewsItem のリストを返す。

        CoinDesk 等の scrape ロボット出力は以下の構造:
            ## 記事タイトル
            本文/リード文
            [リンクテキスト](URL)  ← 存在する場合
        """
        items: list[RawNewsItem] = []
        # h2 見出し（## ）で記事を分割
        sections = re.split(r"\n##\s+", markdown)

        for section in sections[1:]:  # 先頭はページ全体のヘッダーなのでスキップ
            lines = [ln.strip() for ln in section.split("\n") if ln.strip()]
            if not lines:
                continue

            title = lines[0].strip()
            # markdown リンク形式 [text](url) を除去したタイトル
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", title).strip()
            if not title:
                continue

            # URL の抽出: 画像URL・トラッキングURLを除いた最初のリンクを使う
            url_raw: str | None = None
            # markdown リンク形式 [text](url) を全て取得して画像・CDN を除外
            all_links = re.findall(r"\[([^\]]*)\]\((https?://[^)]+)\)", section)
            for _text, _href in all_links:
                # 画像・CDN・アンカーのみのリンクを除外
                if any(x in _href for x in ["_next/image", "cdn.sanity", ".jpg", ".png", ".gif", ".webp", "#"]):
                    continue
                url_raw = _href
                break
            # markdown リンクがなければテキスト中の https:// を探す（画像除外）
            if not url_raw:
                for bare in re.finditer(r"https?://[^\s)>\]]+", section):
                    href = bare.group(0)
                    if not any(x in href for x in ["_next/image", "cdn.sanity", ".jpg", ".png", ".gif", ".webp"]):
                        url_raw = href
                        break

            if not url_raw:
                # URL がない記事はスキップ（バナーや広告ブロックの可能性）
                continue

            # 相対 URL の補完
            if url_raw.startswith("/"):
                from urllib.parse import urlparse as _urlparse

                _p = _urlparse(self._config.target_url)
                url_raw = f"{_p.scheme}://{_p.netloc}{url_raw}"

            try:
                url = Url(value=url_raw)
            except Exception:
                continue

            # summary: 最初の本文行（By xxx 行と見出し行を除く）
            summary_lines = [
                ln for ln in lines[1:] if not ln.startswith("By ") and not ln.startswith("![") and len(ln) > 20
            ]
            summary = summary_lines[0] if summary_lines else None

            # シンボル抽出
            text_for_symbols = f"{title} {summary or ''}"
            symbols = list({m.upper() for m in _CRYPTO_SYMBOLS.findall(text_for_symbols)})

            raw_payload: dict = {
                "title": title,
                "url": url_raw,
                "summary": summary,
                "robot_id": self._config.robot_id,
                "source_name": self._config.source_name,
                "scraped_at": datetime.now(tz=UTC).isoformat(),
                "run_meta": {
                    "status": raw_result.get("status"),
                    "runId": raw_result.get("runId"),
                },
            }

            items.append(
                RawNewsItem(
                    source_name=self._config.source_name,
                    fetch_method=FetchMethod.MAXUN,
                    external_id=None,
                    title=title,
                    summary=summary,
                    url=url,
                    source_published_at=None,
                    language="en",
                    content_type=ContentType.ARTICLE,
                    market_scope=MarketScope.SINGLE_ASSET,
                    symbols=symbols,
                    importance_hint=ImportanceLevel.NORMAL,
                    raw_payload=raw_payload,
                )
            )

        return items

    @staticmethod
    def _matches_symbols(item: RawNewsItem, upper_symbols: list[str]) -> bool:
        """アイテムが指定シンボルのいずれかに関連するかチェックする。"""
        item_symbols = [s.upper() for s in item.symbols]
        if any(s in item_symbols for s in upper_symbols):
            return True
        # シンボルリストにない場合は title/summary のテキストマッチでフォールバック
        text = f"{item.title} {item.summary or ''}"
        return any(s in text.upper() for s in upper_symbols)
