from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from app.errors import problem_responses
from app.services.holidays import HolidayCalendar, HolidayCalendarRead

router = APIRouter(prefix="/holidays", tags=["Holidays"])


def get_holiday_calendar(request: Request) -> HolidayCalendar:
    return request.app.state.holidays


@router.get(
    "/{country}/{year}",
    response_model=HolidayCalendarRead,
    responses=problem_responses(404, 422, 502, 503),
)
def get_holidays(
    country: Annotated[str, Path(pattern=r"^[A-Z]{2}$", description="Uppercase ISO country code")],
    year: Annotated[int, Path(ge=1900, le=2100, description="Calendar year")],
    calendar: Annotated[HolidayCalendar, Depends(get_holiday_calendar)],
) -> HolidayCalendarRead:
    """List public holidays for planning task deadlines, with the data source marked."""
    return calendar.get(country, year)
