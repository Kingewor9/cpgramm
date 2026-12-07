from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str
    bot_username: str = "cpgramm_bot"
    mongo_uri: str
    mongo_db: str = "cpgram"
    admin_telegram_id: int
    webapp_url: str = "http://localhost:5173"
    mini_app_url: str = ""
    public_api_url: str = ""
    webhook_secret: str = "change-me"
    initdata_max_age_seconds: int = 86400
    scheduler_enabled: bool = True
    tick_seconds: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
