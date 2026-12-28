from typing import Annotated

from pydantic import BaseModel, PlainSerializer, field_serializer


def cents(value: float) -> str:
    return f"{value:.2f}"


def joined(value: list[str]) -> str:
    return "+".join(value)


class Order(BaseModel):
    name: str
    price: Annotated[float, PlainSerializer(cents, return_type=str)] = 0.5
    tags: Annotated[list[str], PlainSerializer(joined, return_type=str, when_used="json")] = []
    count: int = 1

    @field_serializer("count")
    def shown(self, value: int) -> str:
        return f"#{value}"


class Cart(BaseModel):
    orders: list[Order]


def main() -> None:
    print(Order(name="a").model_dump_json())
    print(Order(name="a").model_dump_json(exclude_defaults=True))
    print(Order(name="b", price=2.5, tags=["x", "y"], count=2).model_dump_json(exclude_defaults=True))
    print(Order(name="c", price=0.5, tags=["x"]).model_dump(exclude_defaults=True))
    print(Cart(orders=[Order(name="d")]).model_dump_json(exclude_defaults=True))


if __name__ == "__main__":
    main()
