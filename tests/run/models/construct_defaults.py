from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, field_validator, model_validator


class Profile(BaseModel):
    name: str = Field(default="", min_length=1)
    level: int = Field(default=0, ge=1)
    nick: str = "none"
    tags: list[str] = Field(default_factory=list, min_length=1)

    @field_validator("nick")
    @classmethod
    def upper(cls, value: str) -> str:
        return value.upper()

    @field_validator("tags", mode="before")
    @classmethod
    def more(cls, value: list[str]) -> list[str]:
        return [*value, "more"]


class Checked(BaseModel):
    model_config = ConfigDict(validate_default=True)

    name: str = Field(default="", min_length=1)
    nick: str = "none"

    @field_validator("nick")
    @classmethod
    def upper(cls, value: str) -> str:
        return value.upper()


class Span(BaseModel):
    low: int = Field(default=-1, ge=0)
    high: int = -2

    @field_validator("high")
    @classmethod
    def above(cls, value: int, info: ValidationInfo) -> int:
        if "low" in info.data and value < info.data["low"]:
            raise ValueError("high is below low")
        return value

    @model_validator(mode="after")
    def wide(self) -> "Span":
        if self.high == self.low:
            raise ValueError("empty span")
        return self


class Trimmed(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_to_lower=True)

    text: str = " Kept "


def main() -> None:
    print(repr(Profile()))
    print(repr(Profile(nick="bob", tags=[])))
    print(repr(Profile.model_validate_json("{}")))
    for name, level in [("", 1), ("a", 0)]:
        try:
            print(repr(Profile(name=name, level=level)))
        except ValidationError as e:
            print(e)
    try:
        Checked()
    except ValidationError as e:
        print(e)
    print(repr(Checked(name="a")))
    print(repr(Span()), repr(Span(high=3)))
    for high in (-1, -5):
        try:
            print(repr(Span(high=high)))
        except ValidationError as e:
            print(e)
    try:
        Span(low=2, high=2)
    except ValidationError as e:
        print(e)
    print(repr(Trimmed()), repr(Trimmed(text=" Gone ")))


if __name__ == "__main__":
    main()
