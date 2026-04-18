import enum


class NewsSentiment(str, enum.Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class NewsSourceType(str, enum.Enum):
    RSS = "rss"
    API = "api"
    SCRAPING = "scraping"
