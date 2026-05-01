from decimal import Decimal
from typing import Protocol

from src.domain.entity.news import NewsPriceImpactEntity
from src.domain.enums.news import ImpactDirection


class NewsPriceImpactRepository(Protocol):
    """news_price_impact の永続化・検索を担う Port。"""

    async def save(
        self,
        news_analysis_id: int,
        asset_id: int,
        price_at_news: Decimal,
    ) -> NewsPriceImpactEntity:
        """ニュース取得直後に price_at_news だけ記録してレコードを作成する。
        事後価格は update_prices で段階的に埋める。
        """
        ...

    async def update_prices(
        self,
        impact_id: int,
        price_1h_after: Decimal | None,
        price_4h_after: Decimal | None,
        price_24h_after: Decimal | None,
        actual_direction: ImpactDirection | None,
        prediction_correct: bool | None,
    ) -> NewsPriceImpactEntity:
        """事後価格・実際方向・予測正誤を更新する。measure-impact コマンドから呼び出す。"""
        ...

    async def find_pending(
        self,
        asset_id: int,
        limit: int = 100,
    ) -> list[NewsPriceImpactEntity]:
        """price_24h_after が未設定（未計測）のレコードを返す。
        measure-impact コマンドが処理対象を列挙するために使う。
        """
        ...

    async def find_by_analysis_id(self, news_analysis_id: int) -> NewsPriceImpactEntity | None:
        """news_analysis_id でレコードを検索する。重複作成防止に使う。"""
        ...
