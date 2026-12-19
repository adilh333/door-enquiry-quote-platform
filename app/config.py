from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Door Enquiry and Quote Platform"
    app_env: str = "development"
    secret_key: str = "dev-only-change-me"
    access_token_expire_minutes: int = 480
    database_url: str = "sqlite:///./data/platform.db"
    llm_api_key: str = ""
    llm_api_base: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    seed_on_startup: bool = True
    synthetic_data_seed: int = 42
    cookie_name: str = "access_token"
    csrf_cookie_name: str = "csrf_token"


@lru_cache
def get_settings() -> Settings:
    return Settings()
