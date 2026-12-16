import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)


class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    app_env: Literal["dev", "prod"] = "dev"
    database_url: str = "sqlite:///./tasktracker.db"
    attachment_dir: Path = Path("uploads")
    holidays_base_url: AnyHttpUrl = AnyHttpUrl("https://nagerholidays.com")
    holidays_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    holidays_cache_seconds: int = Field(default=300, ge=1, le=86400)
    report_demo_delay_seconds: float = Field(default=0, ge=0, le=5)
    jwt_secret: SecretStr | None = None
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def empty_key_is_unset(cls, value):
        return None if value == "" else value

    @model_validator(mode="after")
    def validate_key(self):
        if self.jwt_secret is None and self.app_env == "prod":
            raise ValueError("JWT_SECRET is required in prod")
        if self.jwt_secret is not None and len(self.jwt_secret.get_secret_value().encode()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 bytes")
        return self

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
