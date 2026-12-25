from datetime import date

from pydantic import BaseModel, Field, field_validator

EntryDate = date


class Entry(BaseModel):
    title: str
    date: EntryDate | None = None
    until: EntryDate | None = None


class Day(BaseModel):
    date: date


class Checked(BaseModel):
    code: str = Field(default="ab", validate_default=True)
    plain: str = "ab"

    @field_validator("code", "plain")
    @classmethod
    def upper(cls, value: str) -> str:
        return value.upper()


def main() -> None:
    print(repr(Entry(title="a")))
    print(repr(Entry(title="b", date=date(2026, 1, 2))))
    print(repr(Entry.model_validate_json('{"title": "c", "date": "2026-03-04"}')))
    print(repr(Day(date=date(2026, 5, 6))))
    print(repr(Checked()))
    print(repr(Checked.model_validate_json("{}")))


if __name__ == "__main__":
    main()
