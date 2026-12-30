from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ValidationError


class Rota(BaseModel):
    by_day: dict[date, list[str]] = {}
    at: dict[datetime, int] = {}
    hours: dict[time, int] = {}
    spans: dict[timedelta, int] = {}
    ids: dict[UUID, int] = {}
    prices: dict[Decimal, int] = {}
    files: dict[Path, int] = {}


def main() -> None:
    r = Rota(
        by_day={date(2026, 1, 2): ["a"], date(2026, 1, 1): []},
        at={datetime(2026, 1, 2, 3, 4): 1},
        hours={time(3, 4, 5): 2},
        spans={timedelta(days=1, seconds=5): 3},
        ids={UUID("12345678123456781234567812345678"): 4},
        prices={Decimal("1.50"): 5},
        files={Path("a/b"): 6},
    )
    text = r.model_dump_json()
    print(text)
    print(r.model_dump(mode="json"))
    print(Rota.model_validate_json(text) == r)
    print(r.model_dump_json(include={"by_day": {"__all__": {0}}, "ids": True}))
    print(r.model_dump_json(exclude={"by_day": {"__all__": {0}}, "ids": True}))
    for bad in ['{"by_day": {"x": []}}', '{"ids": {"q": 1}}', '{"prices": {"z": 1}}']:
        try:
            Rota.model_validate_json(bad)
        except ValidationError as e:
            print(e)
    print(Rota.model_json_schema())


if __name__ == "__main__":
    main()
