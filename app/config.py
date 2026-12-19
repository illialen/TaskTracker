import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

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
    cors_origins: str | None = None
    require_https: bool | None = None

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, value: str | None) -> str | None:
        if value is None:
            return None
        origins = []
        for origin in value.split(","):
            origin = origin.strip()
            if not origin:
                continue
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or any(char.isspace() or char in "*\\" for char in origin)
            ):
                raise ValueError("CORS_ORIGINS must contain explicit HTTP origins")
            if parsed.port == 0:
                raise ValueError("CORS origin port must be positive")
            origins.append(f"{parsed.scheme}://{parsed.netloc}")
        return ",".join(dict.fromkeys(origins))

    @property
    def allowed_origins(self) -> list[str]:
        if self.cors_origins is not None:
            return self.cors_origins.split(",") if self.cors_origins else []
        return ["http://localhost:5173", "http://127.0.0.1:5173"] if self.app_env == "dev" else []

    @property
    def https_only(self) -> bool:
        return self.app_env == "prod" if self.require_https is None else self.require_https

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
