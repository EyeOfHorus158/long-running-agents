"""Building blocks shared by the other model modules."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Base for every platform model: unknown fields are an error, never silently dropped."""

    model_config = ConfigDict(extra="forbid")


class DateRange(StrictModel):
    """An inclusive range of calendar days; `start <= end` is validated at CP3."""

    start: date
    end: date
