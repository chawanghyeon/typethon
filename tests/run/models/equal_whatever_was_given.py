from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float = 0.0


def main() -> None:
    a, b = Item(name="a"), Item(name="a", price=0.0)
    print(sorted(a.model_fields_set), sorted(b.model_fields_set), a == b, a != b)
    print(a == Item(name="a", price=1.0), a.model_dump(exclude_unset=True) == b.model_dump(exclude_unset=True))


if __name__ == "__main__":
    main()
