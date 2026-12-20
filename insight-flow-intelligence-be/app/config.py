from functools import lru_cache

from psycopg.conninfo import make_conninfo
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InsightFlow API"
    # Either a full DATABASE_URL, or the POSTGRES_* parts below (used by Docker Compose).
    database_url: str = ""
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "insightflow"
    postgres_password: str = ""
    postgres_db: str = "insightflow"
    data_dir: str = "/data/tvshows"
    openai_api_key: str = ""
    openai_model: str = "gpt-5.6-sol"
    openai_timeout_seconds: float = Field(default=60.0, gt=0)
    # One origin or a comma-separated list, e.g. "http://localhost:3000,https://bi.example.com".
    frontend_origin: str = "http://localhost:3000"
    query_timeout_ms: int = Field(default=15_000, ge=100, le=300_000)
    max_query_rows: int = Field(default=500, ge=1, le=10_000)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def build_database_url(self) -> "Settings":
        if not self.database_url.strip():
            self.database_url = make_conninfo(
                host=self.postgres_host,
                port=self.postgres_port,
                user=self.postgres_user,
                password=self.postgres_password or None,
                dbname=self.postgres_db,
            )
        return self

    @property
    def frontend_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.frontend_origin.split(",") if origin.strip()]

    @property
    def copilot_mode(self) -> str:
        return "openai" if self.openai_api_key.strip() else "demo"


@lru_cache
def get_settings() -> Settings:
    return Settings()
