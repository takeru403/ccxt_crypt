from pydantic_settings import BaseSettings


class DatabaseConfig(BaseSettings):
    url: str = "postgresql+asyncpg://postgres:postgres@localhost:5434/ccxt_crypt"
    echo: bool = False

    model_config = {"env_prefix": "DATABASE_", "env_file": ".env", "extra": "ignore"}


class SlackConfig(BaseSettings):
    """Slack Incoming Webhook の設定。

    SLACK_WEBHOOK_URL が空の場合は通知をスキップする。
    """

    webhook_url: str = ""
    timeout_seconds: float = 10.0

    model_config = {"env_prefix": "SLACK_", "env_file": ".env", "extra": "ignore"}


class ExchangeConfig(BaseSettings):
    """取引所接続設定。

    EXCHANGE_TYPE で使用する取引所を切り替える（デフォルト: gmo）。
    """

    exchange_type: str = "gmo"  # "gmo" | "bybit"

    # GMO Coin
    gmo_api_key: str = ""
    gmo_api_secret: str = ""

    # Bybit (後方互換)
    bybit_api_key: str = ""
    bybit_secret: str = ""
    sandbox: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}


class MaxunConfig(BaseSettings):
    """Maxun スクレイパーサービスへの接続設定。"""

    base_url: str = "http://localhost:8080"
    api_key: str = ""
    timeout_seconds: int = 180

    model_config = {"env_prefix": "MAXUN_", "env_file": ".env", "extra": "ignore"}


class OpenAIConfig(BaseSettings):
    """OpenAI API の設定。"""

    api_key: str = ""
    timeout_seconds: float = 60.0

    model_config = {"env_prefix": "OPENAI_", "env_file": ".env", "extra": "ignore"}


class AppConfig(BaseSettings):
    db: DatabaseConfig = DatabaseConfig()
    exchange: ExchangeConfig = ExchangeConfig()
    maxun: MaxunConfig = MaxunConfig()
    slack: SlackConfig = SlackConfig()
    openai: OpenAIConfig = OpenAIConfig()


app_config = AppConfig()
