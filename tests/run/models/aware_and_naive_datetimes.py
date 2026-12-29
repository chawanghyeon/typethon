from datetime import datetime, timedelta, timezone
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, NaiveDatetime, ValidationError


class Slot(BaseModel):
    start: AwareDatetime
    local: NaiveDatetime | None = None
    end: Annotated[AwareDatetime | None, Field(description="when it ends")] = None


def tried(text: str) -> None:
    try:
        slot = Slot.model_validate_json(text)
        print(slot.start.isoformat(), slot.local, slot.start.utcoffset(), slot.model_dump_json())
    except ValidationError as e:
        print(e)


def main() -> None:
    zone = timezone(timedelta(hours=9))
    print(Slot(start=datetime(2024, 5, 1, 9, tzinfo=zone), local=datetime(2024, 5, 1)))
    try:
        Slot(start=datetime(2024, 5, 1, 9), local=datetime(2024, 5, 1, tzinfo=zone))
    except ValidationError as e:
        print(e.error_count(), [(d["loc"], d["type"], d["msg"]) for d in e.errors()])
    tried('{"start": "2024-05-01T09:00:00+09:00", "local": "2024-05-01T09:00:00"}')
    tried('{"start": "2024-05-01T09:00:00", "local": "2024-05-01T09:00:00Z"}')
    tried('{"start": 1714521600, "local": null}')
    tried('{"start": "x", "local": 5}')
    print(Slot.model_json_schema())


if __name__ == "__main__":
    main()
