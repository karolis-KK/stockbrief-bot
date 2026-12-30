from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433

    quote_cache_ttl_seconds: PositiveInt = 300
    quote_cache_max_size: PositiveInt = 256
    yahoo_timeout_seconds: PositiveInt = 8
    yahoo_max_attempts: int = Field(default=3, ge=1, le=5)
    yahoo_requests_per_second: PositiveInt = 4

    # Singular quote timeout (how long we're willing to wait)
    quote_max_age_days: PositiveInt = 4

    # Whole report timeout
    report_timeout_seconds: PositiveInt = 90

    gmail_address: str | None = None
    gmail_app_password: SecretStr | None = None


settings = Settings()
