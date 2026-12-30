from typing import Annotated

from pydantic import BaseModel, Field, PositiveInt, ValidationError, conint, constr


class M(BaseModel):
    xs: list[PositiveInt] = Field(default=[], max_length=2)
    s: set[PositiveInt] = Field(default=set(), max_length=2)
    d: dict[Annotated[str, Field(min_length=2)], PositiveInt] = Field(default={}, max_length=2)
    t: tuple[PositiveInt, ...] = Field(default=(), max_length=2)
    f: tuple[PositiveInt, Annotated[str, Field(pattern="^a")]] = (1, "a")
    n: list[list[PositiveInt | None]] = []
    k: dict[int, PositiveInt] = {}
    z: tuple[Annotated[float, Field(ge=1, lt=5)], ...] = ()
    o: list[conint(multiple_of=5)] | None = None  # type: ignore
    c: list[constr(max_length=3)] = []  # type: ignore


def shown(text: str) -> None:
    try:
        print(M.model_validate_json(text))
    except ValidationError as e:
        print(e)


def main() -> None:
    try:
        M(xs=[1, -1, 2])
    except ValidationError as e:
        print(e)
    try:
        M(xs=[1, -1], s={1, -1, 2, 3}, d={"a": -1, "bb": 0}, t=(1, -1, 2), f=(0, "b"))
    except ValidationError as e:
        print(e)
    try:
        M(t=(1, -1, 2, 3), n=[[1, None, -1], [-2]], k={3: 0}, z=(0.5, 7.0), o=[5, 6], c=["abcd", "abc"])
    except ValidationError as e:
        print(e)
    print(M(xs=[1, 2], d={"aa": 1}, n=[[None]], o=[10], c=["é"]).model_dump_json())
    shown('{"xs": [1, -1, 2]}')
    shown('{"xs": [1, -1], "s": [1, -1, 2, 3], "d": {"a": -1, "bb": 0}, "t": [1, -1, 2], "f": [0, "b"]}')
    shown('{"s": [1, -1, 2], "d": {"aa": -1, "bb": 1, "cc": 1, "dd": 1}, "t": [1, -1, 2, 5]}')
    shown('{"n": [[1, null, -1], [-2], ["x"]], "k": {"3": 0}, "z": [0.5, 7.0], "o": [5, 6], "c": ["abcd", "abc"]}')
    shown('{"n": [[1, null, 3], []], "k": {"3": 5}, "z": [1, 2.0], "o": [5, 60], "c": ["abc"]}')


if __name__ == "__main__":
    main()
