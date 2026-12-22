from enum import Enum
from typing import Generic, Literal, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    computed_field,
    field_validator,
    model_validator,
)

T = TypeVar("T")


class Color(str, Enum):  # noqa: UP042
    RED = "red"
    BLUE = "blue"


class In(BaseModel):
    a: int
    b: str | None = None


def stamp() -> list[int]:
    return [7, 7]


class M(BaseModel):
    x: In
    d: dict[str, int | None] = {}
    items: list[In | None] = []
    f: float = 1.0
    name: str = Field(default="abc", min_length=2, alias="nameAlias")
    made: list[int] = Field(default_factory=stamp)
    color: Color = Color.RED
    mode: Literal["r", "w"] = "r"
    tags: set[str] = set()
    pair: tuple[int, str] = (1, "p")
    either: int | str = 5

    @field_validator("name")
    @classmethod
    def checked(cls, v: str) -> str:
        if v == "bad":
            raise ValueError("no bad")
        return v.strip()

    @computed_field
    @property
    def total(self) -> int:
        return self.x.a + len(self.items)


class S(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    s: str = Field(max_length=3)
    n: int = 0
    note: str | None = Field(default=None, min_length=2)

    @field_validator("n", mode="before")
    @classmethod
    def more(cls, v: int) -> int:
        return v + 1

    @field_validator("n")
    @classmethod
    def small(cls, v: int) -> int:
        if v > 5:
            raise ValueError("big")
        assert v != 4, "four"
        return v

    @model_validator(mode="after")
    def no_x(self) -> "S":
        if self.s == "x":
            raise ValueError("x!")
        return self


class Page(BaseModel, Generic[T]):
    items: list[T]
    size: int = Field(default=10, ge=1, le=50, multiple_of=5)


def read_m(text: str) -> str:
    try:
        return repr(M.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def read_s(text: str) -> str:
    try:
        return repr(S.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def make_s(s: str, n: int, note: str | None = None) -> str:
    try:
        return str(S(s=s, n=n, note=note))
    except ValidationError as e:
        return str(e)


def main() -> None:
    m = M(x=In(a=1), d={"q": None, "r": 1}, items=[None, In(a=2)], nameAlias="it's")
    print(m, repr(m), f"{m}", sep="\n")
    print(m.model_dump_json())
    print(m.model_dump_json(exclude_none=True))
    print(m.model_dump_json(by_alias=True, indent=2))
    print(read_m('{"x": '))
    print(
        read_m(
            '{"x": {"a": "z", "b": [1, 2.5, true, null, {"k": "it\'s"}]}, "nameAlias": " x", "d": {"k": "zz"},'
            ' "items": [{"a":1}, 5], "f": "long long long long long long long long long long long long text"}'
        )
    )
    print(read_m('{"x": {"a": 1}, "nameAlias": "bad", "color": "green", "mode": "x", "pair": [1], "either": []}'))
    print(read_m("[1]"))
    print(read_m('{"x": {"a": "12", "b": "é\\u00e9"}, "nameAlias": " ok ", "tags": ["a", "a"], "either": "5"}'))
    print(read_m('{"x": {"a": 1.0}, "color": "blue", "mode": "w", "pair": [3, "z"], "f": 3, "made": []}'))
    print(read_s('{"s": " x ", "n": 1}'))
    print(read_s('{"s": " ab ", "n": 2, "note": "  hi  "}'))
    print(read_s('{"s": " abcd ", "n": 9, "note": " h ", "zz": {"a": 1}}'))
    print(make_s("  abcd  ", 9), make_s("  ab  ", 3), make_s(" x ", 1), make_s("x" * 60, 1), sep="\n")
    print(make_s(" y ", 1, " n1 "), make_s(" y ", 1, " n "))
    page = Page[In](items=[In(a=3)], size=5)
    print(page.model_dump_json(), page.size)
    print(Page[int].model_validate_json('{"items": [1, "2"]}').items)
    try:
        print(Page[int].model_validate_json('{"items": [1, "z"], "size": 7}').items)
    except ValidationError as e:
        print(str(e).splitlines()[2])


if __name__ == "__main__":
    main()
