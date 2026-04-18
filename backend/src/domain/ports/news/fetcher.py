from typing import Protocol

from src.domain.entity.news import RawNewsItem


class NewsFetcher(Protocol):
    """ニュースソースからRawNewsItemを取得するPort。

    実装クラスはRSSフィーダー・外部API・スクレイパーなど取得方式ごとに用意し、
    このProtocolに適合させることでinfra層への依存をdomain層から排除する。
    """

    async def fetch(self, symbols: list[str] | None = None) -> list[RawNewsItem]:
        """ニュースを取得してRawNewsItemのリストを返す。

        Args:
            symbols: 絞り込む銘柄シンボルのリスト（例: ['BTC', 'ETH']）。
                     None の場合はソースが提供する全記事を返す。

        Returns:
            取得した生ニュースアイテムのリスト。重複排除は呼び出し側（UseCase）が行う。
        """
        ...
