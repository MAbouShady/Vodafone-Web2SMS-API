from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Vodafone Web2SMS credentials
    vf_account_id: str
    vf_password: str
    vf_secret_key: str
    vf_sender: str
    vf_url: str = "https://e3len.vodafone.com.eg/web2sms/sms/submit/"
    vf_timeout_seconds: float = 20.0

    # Swagger UI (/docs), ReDoc (/redoc) and /openapi.json. Off by default.
    enable_docs: bool = False

    # Comma-separated list of keys clients send in the X-API-Key header
    api_keys: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("api_keys", mode="before")
    @classmethod
    def split_keys(cls, v):
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
