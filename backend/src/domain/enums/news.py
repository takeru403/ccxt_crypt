import enum


class FetchMethod(enum.StrEnum):
    """ニュース取得手段。RawNewsItem.fetch_method に使う。"""

    RSS = "rss"
    API = "api"
    PLAYWRIGHT = "playwright"
    MAXUN = "maxun"


class ContentType(enum.StrEnum):
    """記事の種別。戦略側でニュース種別ごとの重み付けに使う。"""

    ARTICLE = "article"
    PRESS_RELEASE = "press_release"
    SOCIAL = "social"
    REGULATORY = "regulatory"


class MarketScope(enum.StrEnum):
    """ニュースが影響する市場範囲。影響範囲が広いほど戦略での重みを上げる。"""

    SINGLE_ASSET = "single_asset"  # 特定銘柄のみ
    EXCHANGE_SPECIFIC = "exchange_specific"  # 特定取引所のみ（影響範囲は狭い）
    MACRO = "macro"  # 市場全体
    REGULATION = "regulation"  # 規制・法律（最も広範囲）


class ImportanceLevel(enum.StrEnum):
    """取得時点での重要度ヒント。LLM分析の優先キュー制御に使う。"""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"  # ハッキング・規制禁止など即時対応が必要なイベント


class NewsDirection(enum.StrEnum):
    """LLMが判断した価格方向性。旧 NewsSentiment を置き換え。"""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class NewsNovelty(enum.StrEnum):
    """ニュースの新規性。market への織り込み済み度合いの逆数。
    novelty=low の焼き直し記事は direction=bullish でも価格インパクトが小さい。
    """

    LOW = "low"  # 他記事の焼き直し・既知情報
    NORMAL = "normal"
    HIGH = "high"  # 初報・市場未織り込みの新情報


class SourceCategory(enum.StrEnum):
    """ニュースソースのカテゴリ。信頼性・速報性の傾向が異なる。"""

    CRYPTO_NATIVE = "crypto_native"  # CoinDesk, CoinTelegraph など暗号通貨専門メディア
    MAINSTREAM = "mainstream"  # Reuters, Bloomberg などの主流金融メディア
    SOCIAL = "social"  # Reddit, Twitter などのソーシャルメディア


class ImpactDirection(enum.StrEnum):
    """ニュース後の実際の価格変動方向。LLM予測精度の検証に使う。"""

    UP = "up"
    DOWN = "down"
    FLAT = "flat"


class EventType(enum.StrEnum):
    """ニュースのイベント種別。CRITICAL イベントは即時発注制御に使う。"""

    REGULATION = "regulation"  # 規制発表（禁止・承認）
    HACK_EXPLOIT = "hack_exploit"  # ハッキング・エクスプロイト
    ETF_APPROVAL = "etf_approval"  # ETF承認
    PARTNERSHIP = "partnership"  # 大手企業との提携
    UPGRADE_FORK = "upgrade_fork"  # プロトコルアップグレード・フォーク
    MARKET_GENERAL = "market_general"  # 一般的な市況コメント
    NONE = "none"
