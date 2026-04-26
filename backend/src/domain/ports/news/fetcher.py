from typing import Protocol

from src.domain.entity.news import RawNewsItem


class NewsFetcher(Protocol):
    """ニュースソースから RawNewsItem を取得する Port。

    実装クラスは RSS フィーダー・外部 API・Playwright スクレイパー・
    Maxun REST クライアントなど取得方式ごとに用意し、
    このProtocolに適合させることで infra 層への依存を domain 層から排除する。
    """

    async def fetch(self, symbols: list[str] | None = None) -> list[RawNewsItem]:
        """ニュースを取得して RawNewsItem のリストを返す。

        Args:
            symbols: 絞り込む銘柄シンボルのリスト（例: ['BTC', 'ETH']）。
                     None の場合はソースが提供する全記事を返す。

        Returns:
            取得した生ニュースアイテムのリスト。
            重複排除・canonical化は呼び出し側（UseCase）が行う。
            raw_payload には取得した生 JSON をそのまま含めること。
        """
        ...
