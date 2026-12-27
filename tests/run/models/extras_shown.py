from pydantic import BaseModel, ConfigDict, Field, ValidationError, computed_field, model_validator


class Span(BaseModel):
    low: int
    high: int
    step: int = 1

    @model_validator(mode="after")
    def ordered(self) -> "Span":
        if self.low > self.high:
            raise ValueError("low above high")
        return self


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")

    size: int

    @model_validator(mode="after")
    def small(self) -> "Loose":
        if self.size > 9:
            raise ValueError("too big")
        return self


def span(low: int, high: int) -> str:
    try:
        return repr(Span(step=2, high=high, low=low))
    except ValidationError as e:
        return str(e)


def loose(size: int) -> str:
    try:
        return repr(Loose(color="red", size=size, depth=3))
    except ValidationError as e:
        return str(e)


class Named(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    first: str = Field(alias="firstName")
    hidden: int = Field(default=0, repr=False)

    @computed_field
    @property
    def size(self) -> int:
        return len(self.first)

    @model_validator(mode="after")
    def filled(self) -> "Named":
        if self.first == "":
            raise ValueError("empty")
        return self


class Bare(BaseModel):
    model_config = ConfigDict(extra="allow")


def main() -> None:
    print(span(1, 2))
    print(span(3, 2))
    print(loose(1))
    print(loose(10))
    print(repr(Loose.model_validate_json('{"tags": ["x", null], "size": 2, "inner": {"k": 1.5}}')))
    print(repr(Named(more=1, first="ab", hidden=3)))
    print(str(Named(firstName="abc", other="o")))
    try:
        Named(z=1, first="", a=True)
    except ValidationError as e:
        print(e)
    print(repr(Bare()), repr(Bare(a=1, b="c")))


if __name__ == "__main__":
    main()
