import os

from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)

    postgres_user: str
    postgres_password: str = Field(repr=False)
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

    api_token: SecretStr | None = Field(default=None, min_length=32)
    gmail_address: str | None = None
    gmail_app_password: SecretStr | None = None


class SupabaseSettings(Settings):
    model_config = SettingsConfigDict(env_file=".env.supabase", hide_input_in_errors=True)
    postgres_user: str = Field(min_length=1)
    postgres_password: str = Field(min_length=1, repr=False)
    postgres_host: str = Field(pattern=r"^[a-z0-9.-]+\.pooler\.supabase\.com$")
    postgres_port: int = Field(default=5432, ge=5432, le=5432)
    postgres_db: str = "postgres"
    postgres_sslrootcert: str = "system"


# Select the environment before reading any file. Missing production values must fail closed.
environment = os.environ.get("STOCKBRIEF_ENV", "local")
if environment == "supabase":
    settings = SupabaseSettings()
elif environment == "local":
    settings = Settings()
else:
    raise ValueError("STOCKBRIEF_ENV must be local or supabase")
