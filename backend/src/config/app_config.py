from pydantic_settings import BaseSettings


class DatabaseConfig(BaseSettings):
    url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ccxt_crypt"
    echo: bool = False

    model_config = {"env_prefix": "DATABASE_", "env_file": ".env", "extra": "ignore"}


class ExchangeConfig(BaseSettings):
    bybit_api_key: str = ""
    bybit_secret: str = ""
    sandbox: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}


class AppConfig(BaseSettings):
    db: DatabaseConfig = DatabaseConfig()
    exchange: ExchangeConfig = ExchangeConfig()


app_config = AppConfig()
