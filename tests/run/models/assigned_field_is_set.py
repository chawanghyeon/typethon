from typing import Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from typethon import inout


class Quiet(BaseModel):
    start: int = 22
    days: list[str] = []


class Settings(BaseModel):
    language: str = "en"
    rules: dict[str, int] = {}
    muted: bool = False
    count: int = 0
    quiet: Quiet | None = None
    tags: list[str] = []

    @model_validator(mode="after")
    def settle(self) -> "Settings":
        if self.language == "xx":
            self.muted = True
        return self

    def louder(self: inout[Self]) -> None:
        self.count += 1


class Strict(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    a: int = 1
    b: str = "b"

    @field_validator("b")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.lower()


class User(BaseModel):
    name: str
    settings: Settings


PEOPLE: dict[str, User] = {"a": User(name="a", settings=Settings(rules={"x": 1}))}


def change(key: str) -> Settings:
    global PEOPLE
    settings = PEOPLE[key].settings
    settings.language = "pt"
    settings.quiet = Quiet()
    return settings.model_copy(deep=True)


def main() -> None:
    one = Settings(rules={"x": 1})
    one.language = "ko"
    print(one.model_dump(exclude_unset=True))
    print(one.model_copy(deep=True).model_dump(exclude_unset=True))
    print(change("a").model_dump(exclude_unset=True), change("a").model_dump_json(exclude_unset=True))
    print(sorted(one.model_fields_set), sorted(Settings(language="xx").model_fields_set))
    one.louder()
    one.count += 2
    one.tags = ["x"]
    one.tags.append("y")
    one.rules["z"] = 3
    print(one.model_dump(exclude_unset=True), one.count)
    two = Settings()
    two.rules["q"] = 1
    quiet = Quiet(days=["mon"])
    quiet.start = 3
    two.quiet = quiet
    two.muted, two.count = True, 5
    print(two.model_dump(exclude_unset=True), two)
    strict = Strict()
    strict.b = "BIG"
    print(strict.model_dump(exclude_unset=True), strict.model_fields_set)
    print(Settings.model_validate_json('{"language": "xx"}').model_dump(exclude_unset=True))


if __name__ == "__main__":
    main()
