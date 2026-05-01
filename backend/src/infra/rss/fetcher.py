"""RSSNewsFetcher: RSS/Atom フィードからニュースを取得する NewsFetcher 実装。

一つの RSSNewsFetcher インスタンスが一つの scraper_config（= 一つの RSS URL）に対応する。
feedparser で XML をパースして RawNewsItem のリストを返す。
MaxunNewsFetcher と同じく NewsFetcher Protocol に duck typing で適合する。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import aiohttp
import feedparser

from src.domain.entity.news import RawNewsItem
from src.domain.entity.news.source import ScraperConfigEntity
from src.domain.enums.news import ContentType, FetchMethod, ImportanceLevel, MarketScope
from src.domain.value_objects.url import Url

_CRYPTO_SYMBOLS = re.compile(
    r"\b(BTC|ETH|XRP|SOL|ADA|DOGE|AVAX|DOT|LINK|MATIC|UNI|LTC|BCH|ATOM|NEAR|FTM|ARB|OP)\b",
    re.IGNORECASE,
)

_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=30)


class RSSNewsFetcher:
    """RSS/Atom フィードを取得して RawNewsItem のリストを返す NewsFetcher 実装。

    domain 層の NewsFetcher Protocol に適合するため、
    このクラスは Protocol の型チェックなしに duck typing で動作する。
    """

    def __init__(self, config: ScraperConfigEntity) -> None:
        self._config = config

    async def fetch(self, symbols: list[str] | None = None) -> list[RawNewsItem]:
        """RSS フィードを取得してニュース記事のリストを返す。

        Args:
            symbols: 絞り込む銘柄シンボル。None の場合は全記事。
                     取得後に title/summary をキーワードマッチして絞り込む。

        Returns:
            RawNewsItem のリスト。パースできなかった記事はスキップされる。
        """
        xml = await self._fetch_xml(self._config.target_url)
        if not xml:
            return []

        items = self._parse_feed(xml)

        if symbols:
            upper_symbols = [s.upper() for s in symbols]
            items = [i for i in items if self._matches_symbols(i, upper_symbols)]

        return items

    # ------------------------------------------------------------------
    # HTTP 取得
    # ------------------------------------------------------------------

    async def _fetch_xml(self, url: str) -> str | None:
        """RSS フィード XML を取得して文字列で返す。取得失敗時は None。"""
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; ccxt-crypt-news-bot/1.0; "
                "+https://github.com/takeru403/ccxt_crypt)"
            ),
            "Accept": "application/rss+xml, application/atom+xml, text/xml, */*",
        }
        try:
            async with aiohttp.ClientSession(timeout=_DEFAULT_TIMEOUT) as session:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return None
                    return await resp.text()
        except Exception:
            return None

    # ------------------------------------------------------------------
    # パース処理
    # ------------------------------------------------------------------

    def _parse_feed(self, xml: str) -> list[RawNewsItem]:
        """feedparser で RSS/Atom XML をパースして RawNewsItem のリストを返す。"""
        feed = feedparser.parse(xml)
        items: list[RawNewsItem] = []

        for entry in feed.entries:
            item = self._entry_to_raw_news_item(entry)
            if item is not None:
                items.append(item)

        return items

    def _entry_to_raw_news_item(self, entry: feedparser.util.FeedParserDict) -> RawNewsItem | None:
        """feedparser の entry を RawNewsItem に変換する。

        field_mapping で feedparser のキー名を差し替え可能:
        例: {"title": "headline", "url": "link", "summary": "description"}
        """
        mapping = self._config.field_mapping

        title_key = mapping.get("title", "title")
        url_key = mapping.get("url", "link")
        summary_key = mapping.get("summary", "summary")
        external_id_key = mapping.get("external_id", "id")

        title = (getattr(entry, title_key, None) or entry.get(title_key, "")).strip()
        url_raw = (getattr(entry, url_key, None) or entry.get(url_key, "")).strip()

        if not title or not url_raw:
            return None

        try:
            url = Url(value=url_raw)
        except Exception:
            return None

        # summary / description: feedparser は <description> を summary に正規化する
        summary_raw = getattr(entry, summary_key, None) or entry.get(summary_key, None)
        summary: str | None = None
        if summary_raw:
            # HTML タグを除去
            summary = re.sub(r"<[^>]+>", "", str(summary_raw)).strip() or None

        # external_id: <guid> は feedparser が id として保持する
        external_id: str | None = getattr(entry, external_id_key, None) or entry.get(external_id_key, None)
        if external_id is not None:
            external_id = str(external_id).strip() or None

        # 公開日時: feedparser は published_parsed (time.struct_time) として正規化する
        source_published_at: datetime | None = None
        if getattr(entry, "published_parsed", None):
            try:
                import calendar
                ts = calendar.timegm(entry.published_parsed)
                source_published_at = datetime.fromtimestamp(ts, tz=UTC)
            except Exception:
                pass
        elif getattr(entry, "published", None):
            try:
                source_published_at = parsedate_to_datetime(entry.published)
            except Exception:
                pass

        # シンボル抽出（title + summary からキーワードマッチ）
        text_for_symbols = f"{title} {summary or ''}"
        symbols = list({m.upper() for m in _CRYPTO_SYMBOLS.findall(text_for_symbols)})

        raw_payload: dict = {
            "entry": {k: str(v) for k, v in entry.items() if isinstance(v, str)},
            "source_name": self._config.source_name,
            "scraped_at": datetime.now(tz=UTC).isoformat(),
        }

        return RawNewsItem(
            source_name=self._config.source_name,
            fetch_method=FetchMethod.RSS,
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

    @staticmethod
    def _matches_symbols(item: RawNewsItem, upper_symbols: list[str]) -> bool:
        """アイテムが指定シンボルのいずれかに関連するかチェックする。"""
        item_symbols = [s.upper() for s in item.symbols]
        if any(s in item_symbols for s in upper_symbols):
            return True
        text = f"{item.title} {item.summary or ''}"
        return any(s in text.upper() for s in upper_symbols)
