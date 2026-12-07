from functools import lru_cache
from typing import Literal
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = (
        "mysql+pymysql://sentinel:sentinel@127.0.0.1:3306/sentinel?charset=utf8mb4"
    )
    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_backend: str = "redis"
    jwt_secret: str = Field(min_length=32)
    jwt_issuer: str = "sentinel-rbac"
    access_minutes: int = 15
    refresh_days: int = 7
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    demo_password: str | None = None
    log_level: str = "INFO"

    @model_validator(mode="after")
    def production_guards(self):
        if self.cache_backend not in {"redis", "memory"}:
            raise ValueError("Unknown cache backend")
        if self.app_env == "production":
            if self.cache_backend != "redis" or self.database_url.startswith("sqlite"):
                raise ValueError("Production requires MySQL and Redis")
            if not self.cookie_secure or self.demo_password:
                raise ValueError(
                    "Production requires secure cookies and no demo password"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
