"""Building blocks shared by the other model modules."""

from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class StrictModel(BaseModel):
    """Base for every platform model: unknown fields are an error, never silently dropped."""

    model_config = ConfigDict(extra="forbid")


class DateRange(StrictModel):
    """An inclusive range of calendar days."""

    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start > self.end:
            raise ValueError(f"date range starts after it ends: {self.start} > {self.end}")
        return self

    def label(self) -> str:
        """Render as "2026-10-04..2026-10-27", the form the wake message uses."""
        return f"{self.start.isoformat()}..{self.end.isoformat()}"
