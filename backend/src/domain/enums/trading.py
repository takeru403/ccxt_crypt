import enum


class MarketType(enum.StrEnum):
    CRYPTO = "crypto"
    STOCK = "stock"
    FX = "fx"


class AssetType(enum.StrEnum):
    CRYPTO_SPOT = "crypto_spot"
    CRYPTO_FUTURE = "crypto_future"
    STOCK = "stock"
    FX = "fx"


class AccountType(enum.StrEnum):
    SPOT = "spot"
    FUTURE = "future"
    MARGIN = "margin"
    CASH = "cash"


class OrderSide(enum.StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(enum.StrEnum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderStatus(enum.StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    CANCELED = "canceled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class PositionSide(enum.StrEnum):
    LONG = "long"
    SHORT = "short"
    FLAT = "flat"


class RunStatus(enum.StrEnum):
    RUNNING = "running"
    STOPPED = "stopped"
    ERROR = "error"
