from functools import lru_cache
from typing import Annotated

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_DEFAULT_KEY = "change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "RePairLink API"
    VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://repairlink:repairlink@localhost:5440/repairlink"
    SQL_ECHO: bool = False

    SECRET_KEY: str = _INSECURE_DEFAULT_KEY
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:4200"]

    DEFAULT_SEARCH_RADIUS_KM: float = 15.0
    MAX_SEARCH_RADIUS_KM: float = 100.0
    REQUIRE_PROVIDER_VERIFICATION: bool = True

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _check_secret_key(self) -> "Settings":
        if self.ENVIRONMENT == "production" and (
            self.SECRET_KEY == _INSECURE_DEFAULT_KEY or len(self.SECRET_KEY) < 32
        ):
            raise ValueError("SECRET_KEY must be set to a strong value (32+ chars) in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
