from typing import Annotated, Literal

from pydantic import BaseModel, Field


class Track(BaseModel):
    kind: Literal["track"] = "track"
    title: str
    tags: list[str] = []


class Talk(BaseModel):
    kind: Literal["talk"] = "talk"
    who: str


Entry = Annotated[Track | Talk, Field(discriminator="kind")]


class Hour(BaseModel):
    entries: list[Entry]


def main() -> None:
    hour = Hour.model_validate(
        {"entries": [{"kind": "track", "title": "a", "tags": ["x"]}, {"kind": "talk", "who": "b"}]}
    )
    for entry in Hour(entries=[Track(title="1"), Talk(who="2")]).entries:
        hour.entries.append(entry.model_copy(deep=True))
        print(entry.model_dump_json())
    first = hour.entries[0].model_copy(deep=True)
    print(first, len(hour.entries), hour.entries[0].model_dump())
    one: Track | Talk = Talk(who="q")
    print(one.model_copy(deep=True), one.model_copy(update={"who": "z"}))


if __name__ == "__main__":
    main()
