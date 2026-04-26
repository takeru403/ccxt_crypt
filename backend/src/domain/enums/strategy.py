import enum


class StrategyType(enum.StrEnum):
    LPPLS = "lppls"
    LEAD_LAG = "lead_lag"
    COMPOSITE = "composite"


class SignalDirection(enum.StrEnum):
    LONG = "long"
    SHORT = "short"
    NEUTRAL = "neutral"
