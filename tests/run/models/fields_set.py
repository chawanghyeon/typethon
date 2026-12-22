from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float = 0.0
    note: str | None = None


class Special(Item):
    level: int = 1


def main() -> None:
    a = Item(name="a")
    b = Item(name="b", price=2.5)
    c = Item(name="c", note=None)
    print(sorted(a.model_fields_set), sorted(b.model_fields_set), sorted(c.model_fields_set))
    print("price" in b.model_fields_set, "price" in a.model_fields_set, len(c.model_fields_set))
    d = Special(name="d", level=3)
    print(sorted(d.model_fields_set))
    e = b.model_copy(update={"note": "n"})
    print(sorted(e.model_fields_set), sorted(b.model_fields_set))
    print(a.model_dump(exclude_unset=True), b.model_dump(exclude_unset=True))


if __name__ == "__main__":
    main()
