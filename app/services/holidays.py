from collections import OrderedDict
from collections.abc import Callable
from datetime import date
from threading import Lock
from time import monotonic
from typing import Literal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.config import Settings


class ProviderHoliday(BaseModel):
    model_config = ConfigDict(strict=True)

    date: date
    name: str = Field(min_length=1)
    countryCode: str
    nationalHoliday: bool
    holidayTypes: list[str]


class Holiday(BaseModel):
    date: date
    name: str
    national: bool


class HolidayCalendarRead(BaseModel):
    country: str
    year: int
    source: Literal["upstream", "cache"]
    holidays: list[Holiday]


provider_calendar = TypeAdapter(list[ProviderHoliday])


class HolidayCalendar:
    def __init__(
        self,
        config: Settings,
        *,
        clock: Callable[[], float] = monotonic,
        transport: httpx.BaseTransport | None = None,
    ):
        self._config = config
        self._clock = clock
        self._transport = transport
        self._lock = Lock()
        self._cache: OrderedDict[tuple[str, int], tuple[float, list[Holiday]]] = OrderedDict()

    def get(self, country: str, year: int) -> HolidayCalendarRead:
        key = (country, year)
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > self._clock():
                self._cache.move_to_end(key)
                return HolidayCalendarRead(
                    country=country, year=year, source="cache", holidays=cached[1]
                )

        holidays = self._fetch(country, year)
        with self._lock:
            self._cache[key] = (self._clock() + self._config.holidays_cache_seconds, holidays)
            self._cache.move_to_end(key)
            if len(self._cache) > 128:
                self._cache.popitem(last=False)
        return HolidayCalendarRead(country=country, year=year, source="upstream", holidays=holidays)

    def _fetch(self, country: str, year: int) -> list[Holiday]:
        try:
            with httpx.Client(
                base_url=str(self._config.holidays_base_url),
                timeout=self._config.holidays_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.get(f"/api/v4/Holidays/{country}/{year}")
                response.raise_for_status()
            payload = provider_calendar.validate_json(response.content)
            if any(row.countryCode != country or row.date.year != year for row in payload):
                raise ValueError("Unexpected country or year")
        except httpx.RequestError as exc:
            raise HTTPException(503, "Holiday provider unavailable") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(404, "Holiday calendar not found") from exc
            if exc.response.status_code in {429, 503, 504}:
                raise HTTPException(503, "Holiday provider unavailable") from exc
            raise HTTPException(502, "Holiday provider returned an unexpected status") from exc
        except (ValidationError, ValueError) as exc:
            raise HTTPException(502, "Holiday provider returned invalid data") from exc
        return [
            Holiday(date=row.date, name=row.name, national=row.nationalHoliday)
            for row in payload
            if "Public" in row.holidayTypes
        ]
