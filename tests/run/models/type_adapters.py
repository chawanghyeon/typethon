from pydantic import BaseModel, TypeAdapter, ValidationError


class Item(BaseModel):
    name: str
    price: float = 0.0


numbers = TypeAdapter(list[int])
items = TypeAdapter(list[Item])
table = TypeAdapter(dict[str, int])
maybe = TypeAdapter(int | None)
single = TypeAdapter(Item)


def attempt(text: str) -> None:
    try:
        print(items.validate_json(text))
    except ValidationError as e:
        print(e)


def main() -> None:
    print(numbers.validate_json("[1, 2, 3]"))
    print(numbers.dump_json([4, 5]))
    print(numbers.dump_json([4, 5], indent=2))
    print(items.validate_json('[{"name": "a", "price": 1.5}, {"name": "b"}]'))
    print(items.dump_json([Item(name="x", price=2.0)]))
    print(items.dump_python([Item(name="x", price=2.0)]))
    print(table.validate_json('{"a": 1}'), table.dump_json({"b": 2}))
    print(maybe.validate_json("null"), maybe.validate_json("5"))
    print(repr(single.validate_json('{"name": "s"}')), single.dump_json(Item(name="t")))
    print(numbers.validate_python([1, 2]))
    try:
        numbers.validate_json('[1, "x"]')
    except ValidationError as e:
        print(e)
    attempt('[{"name": 1}]')
    attempt('{"name": "a"}')
    attempt("[")


if __name__ == "__main__":
    main()
