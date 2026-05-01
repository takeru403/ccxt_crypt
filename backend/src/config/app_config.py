from pydantic_settings import BaseSettings


class DatabaseConfig(BaseSettings):
    url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ccxt_crypt"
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
    bybit_api_key: str = ""
    bybit_secret: str = ""
    sandbox: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}


class MaxunConfig(BaseSettings):
    """Maxun スクレイパーサービスへの接続設定。

    MAXUN_BASE_URL でホスト・ポートを差し替え可能にする。
    例: http://localhost:8080  /  http://maxun-server:8080
    """

    base_url: str = "http://localhost:8080"
    api_key: str = ""
    timeout_seconds: int = 180

    model_config = {"env_prefix": "MAXUN_", "env_file": ".env", "extra": "ignore"}


class OpenAIConfig(BaseSettings):
    """OpenAI API の設定。

    OPENAI_API_KEY が空の場合は LLMClient の初期化時にエラーになる。
    """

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
