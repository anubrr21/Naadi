from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://naadi:naadi@localhost:5432/naadi"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:3000"]
    dependency_timeout_s: float = 2.0
    data_dir: str = "D:/NAADI-data"


@lru_cache
def get_settings() -> Settings:
    return Settings()
