import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import AnyHttpUrl, BaseModel, Field


class Settings(BaseModel):
    app_env: Literal["dev", "prod"] = "dev"
    database_url: str = "sqlite:///./tasktracker.db"
    attachment_dir: Path = Path("uploads")
    holidays_base_url: AnyHttpUrl = AnyHttpUrl("https://nagerholidays.com")
    holidays_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    holidays_cache_seconds: int = Field(default=300, ge=1, le=86400)
    report_demo_delay_seconds: float = Field(default=0, ge=0, le=5)

    @property
    def report_delay(self) -> float:
        return self.report_demo_delay_seconds if self.app_env == "dev" else 0


def load_settings() -> Settings:
    file_values = dotenv_values(".env", interpolate=False) if Path(".env").is_file() else {}
    values = {}
    for field in Settings.model_fields:
        variable = field.upper()
        if variable in os.environ:
            values[field] = os.environ[variable]
        elif file_values.get(variable) is not None:
            values[field] = file_values[variable]
    return Settings.model_validate(values)


settings = load_settings()
