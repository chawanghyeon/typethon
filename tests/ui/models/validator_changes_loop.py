import json
from typing import Any

from pydantic import BaseModel, field_validator

SEEN: list[str] = ["first"]


class Entry(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def note(cls, v: str) -> str:
        global SEEN
        if len(SEEN) < 4:
            SEEN.append(v)
        return v


def from_text(text: str) -> None:
    for seen in SEEN:
        entry = Entry.model_validate_json(text)
        print(seen, entry.name)


def from_value(data: Any) -> None:
    for seen in SEEN:
        entry: Entry = data
        print(seen, entry.name)


def main() -> None:
    from_text('{"name": "text"}')
    from_value(json.loads('{"name": "value"}'))


if __name__ == "__main__":
    main()
