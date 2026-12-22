from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel


class Event(BaseModel):
    name: str
    at: datetime


def main() -> None:
    ny = ZoneInfo("America/New_York")
    first = Event(name="first", at=datetime(2024, 11, 3, 1, 30, tzinfo=ny))
    second = Event(name="second", at=datetime(2024, 11, 3, 1, 30, tzinfo=ny, fold=1))
    print(first.model_dump_json(), second.model_dump_json())
    print(repr(first.at), repr(second.at), first.at.utcoffset(), second.at.utcoffset())
    loaded = Event.model_validate_json(second.model_dump_json())
    print(loaded.at, loaded.at == second.at, loaded.at.astimezone(ny), loaded.at.astimezone(UTC))


if __name__ == "__main__":
    main()
