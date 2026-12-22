import json
from typing import Any

from pydantic import BaseModel, ValidationError


class Item(BaseModel):
    name: str
    price: float = 0.0
    tags: list[str] = []
    note: str | None = None


class Box(BaseModel):
    label: str
    extra: dict[str, Any]
    pieces: list[Item] = []


def main() -> None:
    item = Item(name="pen", price=1.5, tags=["a", "b"])
    dumped = item.model_dump()
    print(dumped)
    print(dumped["name"], dumped["tags"], len(dumped))
    print(item.model_dump(exclude_none=True))
    print(Item(name="x").model_dump(exclude_defaults=True))
    print(Item(name="x", note="n").model_dump(by_alias=True))
    patch = Item(name="p", price=2.0)
    changes = patch.model_dump(exclude_unset=True)
    print(changes)
    updated = item.model_copy(update=changes)
    print(repr(updated), repr(item))
    print(repr(item.model_copy(update={"note": "fixed"})))

    base = item.model_dump()
    clone = Item(**base)
    print(repr(clone))
    print(repr(Item(**{"name": "z"}, price=3.0)))
    print(repr(Item(price=4.0, **{"name": "w"})))
    try:
        print(Item(**base, name="dup"))
    except TypeError as e:
        print("TypeError", e)

    got = Item.model_validate({"name": "v", "price": 4, "tags": ["t"]})
    print(repr(got))
    try:
        Item.model_validate({"price": 1.0})
    except ValidationError as e:
        print(str(e).splitlines()[0])

    box = Box(label="b", extra={"k": 1, "list": [1, "two", None]}, pieces=[item])
    print(box.extra["k"], box.extra["list"][1], len(box.extra))
    print(box.model_dump())
    print(box.model_dump_json())
    again = Box.model_validate_json('{"label": "c", "extra": {"deep": {"x": [1.5, true]}}}')
    print(again.extra["deep"]["x"][0], again.pieces)

    text = json.dumps({"b": [1, 2.5, "é"], "a": None})
    print(text)
    print(json.dumps({"b": 1, "a": [1, 2]}, indent=2, sort_keys=True))
    print(json.dumps("é", ensure_ascii=False), json.dumps([], indent=2), json.dumps({}))
    loaded = json.loads('{"x": [1, {"y": null}], "z": 1.0}')
    print(loaded, loaded["x"][1], loaded["z"])
    print(json.dumps(loaded), json.dumps(box.model_dump()))
    try:
        json.loads("{bad")
    except ValueError as e:
        print("ValueError", e)


if __name__ == "__main__":
    main()
