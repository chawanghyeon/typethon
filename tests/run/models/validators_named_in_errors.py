from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, EmailStr, Field, HttpUrl, SecretStr, TypeAdapter, ValidationError, model_validator


class After(BaseModel):
    n: int

    @model_validator(mode="after")
    def later(self) -> Self:
        return self


class Before(BaseModel):
    n: int

    @model_validator(mode="before")
    @classmethod
    def sooner(cls, data: Any) -> Any:  # noqa: ANN401
        return data


class Both(BaseModel):
    n: int

    @model_validator(mode="before")
    @classmethod
    def sooner(cls, data: Any) -> Any:  # noqa: ANN401
        return data

    @model_validator(mode="after")
    def later(self) -> Self:
        return self

    @model_validator(mode="after")
    def last(self) -> Self:
        return self


class Plain(BaseModel):
    n: int


class Cat(BaseModel):
    kind: Literal["cat"]


class Dog(BaseModel):
    kind: Literal["dog"]


A = TypeAdapter(list[After])
B = TypeAdapter(list[Before])
C = TypeAdapter(list[Both])
D = TypeAdapter(After)
E = TypeAdapter(dict[str, After])
F = TypeAdapter(tuple[int, After])
G = TypeAdapter(list[Annotated[int, Field(gt=0)]])
H = TypeAdapter(Annotated[int, Field(gt=0)])
ITEMS = TypeAdapter(list[Annotated[Cat | Dog, Field(discriminator="kind")]])
J = TypeAdapter(list[After | Plain])
K = TypeAdapter(After | None)
L = TypeAdapter(list[Annotated[str, Field(min_length=3)]])
M = TypeAdapter(list[date | Decimal])


class Contact(BaseModel):
    a: list[EmailStr]
    b: list[HttpUrl | int]
    c: SecretStr | int
    d: int | bool | None = None


P = TypeAdapter(list[EmailStr])
Q = TypeAdapter(list[HttpUrl])
R = TypeAdapter(dict[str, SecretStr])


def read_a() -> None:
    A.validate_json("3")


def read_b() -> None:
    B.validate_json("3")


def read_c() -> None:
    C.validate_json("3")


def read_d() -> None:
    D.validate_json("3")


def read_e() -> None:
    E.validate_json("3")


def read_f() -> None:
    F.validate_json("3")


def read_g() -> None:
    G.validate_json("3")


def read_h() -> None:
    H.validate_json("-3")


def read_items() -> None:
    ITEMS.validate_json("3")


def read_j() -> None:
    J.validate_json("3")


def read_k() -> None:
    K.validate_json("3")


def read_l() -> None:
    L.validate_json("3")


def read_m() -> None:
    M.validate_json("3")


def read_p() -> None:
    P.validate_json("3")


def read_q() -> None:
    Q.validate_json("3")


def read_r() -> None:
    R.validate_json("3")


def shown(read: Callable[[], None]) -> None:
    try:
        read()
    except ValidationError as e:
        print(e.title)


def main() -> None:
    for read in (
        read_a,
        read_b,
        read_c,
        read_d,
        read_e,
        read_f,
        read_g,
        read_h,
        read_items,
        read_j,
        read_k,
        read_l,
        read_m,
        read_p,
        read_q,
        read_r,
    ):
        shown(read)
    try:
        J.validate_json("[3]")
    except ValidationError as e:
        print(e)
    try:
        Contact.model_validate_json('{"a": ["x"], "b": ["y"], "c": [], "d": "z"}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
