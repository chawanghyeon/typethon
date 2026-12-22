from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, PlainSerializer, ValidationError


def shout(value: str) -> str:
    return value.upper()


def positive(value: int) -> int:
    if value < 0:
        raise ValueError("must not be negative")
    return value


def trimmed(value: str) -> str:
    return value.strip()


def cents(value: float) -> str:
    return f"{value:.2f} EUR"


class Order(BaseModel):
    name: Annotated[str, BeforeValidator(trimmed), AfterValidator(shout)]
    count: Annotated[int, AfterValidator(positive)] = 1
    price: Annotated[float, PlainSerializer(cents, return_type=str)] = 0.5


def main() -> None:
    order = Order(name="  hammer ", count=3, price=2.5)
    print(order)
    print(order.model_dump_json())
    try:
        Order(name="saw", count=-1)
    except ValidationError as e:
        print(e)
    print(Order.model_validate_json('{"name": " a ", "count": 4}'))


if __name__ == "__main__":
    main()
