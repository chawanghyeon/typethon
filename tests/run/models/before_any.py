from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    RootModel,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from typethon import own


def from_text(value: Any) -> Any:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",")]
    raise ValueError("a text of names")


def size_of(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, bool):
        raise ValueError("no flag")
    return 0


class Item(BaseModel):
    sku: str
    count: int = Field(ge=1)

    @field_validator("count", mode="before")
    @classmethod
    def whole(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("must be a whole number")
        return value


class Order(BaseModel):
    names: Annotated[list[str], BeforeValidator(from_text)] = []
    size: Annotated[int, Field(le=5), BeforeValidator(size_of)] = 1
    low: float | None = None
    high: float | None = None
    items: list[Item] = []

    @field_validator("low", "high", mode="before")
    @classmethod
    def check_limit(cls, value: Any) -> Any:
        if value is not None and isinstance(value, bool):
            raise ValueError("must be a number or null")
        assert not isinstance(value, str), "no text"
        return value


class Everything(BaseModel):
    a: int
    b: str

    @field_validator("*", mode="before")
    @classmethod
    def unwrapped(cls, value: Any, info: ValidationInfo) -> Any:
        if isinstance(value, dict):
            if "value" not in value:
                raise ValueError(f"no value for {info.field_name}")
            return value["value"]
        return value


class Pair(BaseModel):
    first: int
    second: int

    @field_validator("second", mode="before")
    @classmethod
    def follows(cls, value: Any, info: ValidationInfo) -> Any:
        if value == "same" and "first" in info.data:
            return info.data["first"]
        return value


class Loud(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")
    level: int = Field(default=3, alias="lv")

    @field_validator("level", mode="before")
    @classmethod
    def shown(cls, value: Any) -> Any:
        print("level gets", value)
        return value


class Checked(BaseModel):
    model_config = ConfigDict(validate_default=True)
    level: int = 3
    tags: list[str] = ["x"]

    @field_validator("level", "tags", mode="before")
    @classmethod
    def shown(cls, value: Any) -> Any:
        print("default gets", value)
        return value


class Several(BaseModel):
    n: int = Field(le=100)

    @field_validator("n")
    @classmethod
    def after_both(cls, value: int) -> int:
        if value == 7:
            raise ValueError("seven")
        return value

    @field_validator("n", mode="before")
    @classmethod
    def second(cls, value: Any) -> Any:
        if value == "bad":
            raise ValueError("second refuses")
        return value

    @field_validator("n", mode="before")
    @classmethod
    def first(cls, value: Any) -> Any:
        if isinstance(value, str) and value.startswith("n"):
            return value[1:]
        return value

    @field_validator("n")
    @classmethod
    def after_none(cls, value: int) -> int:
        if value == 8:
            raise ValueError("eight")
        return value


class Child(Several):
    m: int = 0


class Codes(RootModel[list[int]]):
    @field_validator("root", mode="before")
    @classmethod
    def split(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.split()
        return value


class Span(BaseModel):
    low: int
    high: int

    @field_validator("low", "high", mode="before")
    @classmethod
    def plain(cls, value: Any) -> Any:
        return value

    @model_validator(mode="after")
    def ordered(self) -> "Span":
        if self.low > self.high:
            raise ValueError("low is above high")
        return self


def shown_order(text: str) -> None:
    try:
        print(repr(Order.model_validate_json(text)))
    except ValidationError as e:
        print(e)


def shown_several(value: own[Any], again: own[Any]) -> None:
    try:
        print(repr(Several.model_validate({"n": value})))
    except ValidationError as e:
        print(e)
    try:
        print(repr(Child(n=again, m=1)))
    except ValidationError as e:
        print(e)


def shown_everything(a: Any, b: Any) -> None:
    try:
        print(repr(Everything(a=a, b=b)))
    except ValidationError as e:
        print(e)


def read_texts() -> None:
    shown_order('{"names": "a, b ,c", "size": "four", "low": 1, "high": null}')
    shown_order('{"names": 3, "size": true, "low": false, "high": "2"}')
    shown_order('{"size": "too long", "items": [{"sku": "a", "count": 1}, {"sku": "b", "count": "2"}]}')
    shown_order('{"items": [{"sku": "a", "count": 0}, {"sku": 5, "count": true}]}')
    shown_order("{}")


def call_with_values() -> None:
    print(repr(Order(names="x,y", size="abc", low=2, items=[Item(sku="a", count=2)])))
    try:
        print(repr(Order(names=[], size=False, low="1")))
    except ValidationError as e:
        print(e)
    try:
        print(repr(Item(sku="a", count=0)))
    except ValidationError as e:
        print(e)
    shown_everything({"value": 4}, "text")
    shown_everything({"value": "4"}, {"value": "x"})
    shown_everything({"other": 4}, {"value": 1})
    shown_everything([1], None)
    print(repr(Pair(first=2, second="same")))
    print(repr(Pair.model_validate({"first": "3", "second": "same"})))


def read_defaults() -> None:
    print(repr(Loud()))
    print(repr(Loud(lv="4")))
    print(repr(Loud(level=5)))
    print(repr(Checked()))
    print(repr(Checked(level="9", tags=[])))
    print(repr(Checked.model_validate({"level": 1})))


def main() -> None:
    read_texts()
    call_with_values()
    read_defaults()
    for value in ["n5", "bad", "nbad", "n7", "n8", "n101", "x"]:
        shown_several(value, value)
    shown_several(1.5, 1.5)
    print(repr(Codes("1 2 3")))
    print(repr(Codes.model_validate_json('"4 5"')))
    try:
        print(repr(Codes("1 x")))
    except ValidationError as e:
        print(e)
    print(repr(Span(low="1", high=2)))
    try:
        print(repr(Span(low="3", high=2)))
    except ValidationError as e:
        print(e)
    try:
        print(repr(Span.model_validate_json('{"low": "3", "high": 2}')))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
