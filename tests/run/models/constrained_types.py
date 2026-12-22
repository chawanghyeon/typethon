from typing import Annotated

from pydantic import (
    BaseModel,
    Field,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    ValidationError,
    conint,
    conlist,
    constr,
)


class Order(BaseModel):
    qty: PositiveInt
    price: PositiveFloat = 1.5
    code: constr(strip_whitespace=True, min_length=2, max_length=5) = "ab"  # type: ignore
    stock: NonNegativeInt | None = None
    level: conint(ge=1, le=9) = 3  # type: ignore
    bonus: Annotated[PositiveInt, Field(le=100)] = 10
    tags: conlist(str, min_length=1) = ["x"]  # type: ignore


def build(qty: int, price: float, code: str, stock: int | None) -> str:
    try:
        return repr(Order(qty=qty, price=price, code=code, stock=stock))
    except ValidationError as e:
        return str(e)


def read(text: str) -> str:
    try:
        return repr(Order.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def total(limit: PositiveInt, step: NonNegativeInt = 0) -> int:
    return limit + step


def main() -> None:
    print(build(3, 2.5, "  abc ", 4))
    print(build(0, -1.0, " a ", -1))
    print(build(2, 1.0, "toolongcode", None))
    print(read('{"qty": 5, "code": " xy ", "stock": 0, "level": 9, "bonus": 100, "tags": ["a", "b"]}'))
    print(read('{"qty": 0, "price": -2, "code": " x ", "stock": -3, "level": 10, "bonus": 101, "tags": []}'))
    print(read('{"qty": "7", "level": 0, "bonus": 0}'))
    print(total(2, 3), Order(qty=1).model_dump_json())


if __name__ == "__main__":
    main()
