from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    telegram_bot_token: str
    owner_telegram_id: int
    allowed_user_ids: str = ""

    anthropic_api_key: str
    digest_model: str = "claude-sonnet-4-6"
    classify_model: str = "claude-haiku-4-5-20251001"

    timezone: str = "Europe/London"
    digest_times: str = "06:00,10:00,14:00,18:00,22:00"

    market_open_hour: int = 8
    market_close_hour: int = 21
    poll_interval_market_seconds: int = 300
    poll_interval_offhours_seconds: int = 1200
    news_lookback_hours: int = 24

    finnhub_api_key: str = ""
    fmp_api_key: str = ""

    donate_url: str = ""
    donate_text: str = "If this bot is useful to you, you can support its development."
    donate_stars_amounts: str = "50,100,250"

    alert_llm_commentary: bool = False
    max_tracked_symbols: int = 100

    database_path: str = "data/bot.db"
    log_level: str = "INFO"
    http_timeout_seconds: float = 15.0
    http_max_retries: int = 3

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @field_validator("digest_times")
    @classmethod
    def _validate_digest_times(cls, value: str) -> str:
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue
            hh, _, mm = part.partition(":")
            hour = int(hh)
            minute = int(mm) if mm else 0
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError(f"invalid digest time: {part}")
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def db_path(self) -> Path:
        return Path(self.database_path)

    @property
    def allowed_ids(self) -> set[int]:
        ids: set[int] = set()
        for part in self.allowed_user_ids.split(","):
            part = part.strip()
            if part:
                ids.add(int(part))
        return ids

    @property
    def authorised_ids(self) -> set[int]:
        return {self.owner_telegram_id} | self.allowed_ids

    @property
    def digest_time_list(self) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        for part in self.digest_times.split(","):
            part = part.strip()
            if not part:
                continue
            hh, _, mm = part.partition(":")
            out.append((int(hh), int(mm) if mm else 0))
        return out

    @property
    def donate_star_amount_list(self) -> list[int]:
        out: list[int] = []
        for part in self.donate_stars_amounts.split(","):
            part = part.strip()
            if part:
                out.append(int(part))
        return out

    @property
    def finnhub_enabled(self) -> bool:
        return bool(self.finnhub_api_key.strip())

    @property
    def fmp_enabled(self) -> bool:
        return bool(self.fmp_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
