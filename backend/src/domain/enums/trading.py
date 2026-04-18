import enum


class MarketType(str, enum.Enum):
    CRYPTO = "crypto"
    STOCK = "stock"
    FX = "fx"


class AssetType(str, enum.Enum):
    CRYPTO_SPOT = "crypto_spot"
    CRYPTO_FUTURE = "crypto_future"
    STOCK = "stock"
    FX = "fx"


class AccountType(str, enum.Enum):
    SPOT = "spot"
    FUTURE = "future"
    MARGIN = "margin"
    CASH = "cash"


class OrderSide(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, enum.Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"
    CANCELED = "canceled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class PositionSide(str, enum.Enum):
    LONG = "long"
    SHORT = "short"
    FLAT = "flat"


class RunStatus(str, enum.Enum):
    RUNNING = "running"
    STOPPED = "stopped"
    ERROR = "error"
