from typing import Any

from typethon import own


def keep(x: own[Any]) -> Any:
    return x


def size(x: Any) -> int:
    return len(x)


def describe(record: dict[str, Any]) -> str:
    name: str = record["name"]
    tags: list[str] = record["tags"]
    return name + ":" + ",".join(tags)


def main() -> None:
    print(keep(1))
    print(keep("text"))
    print(keep([1, 2, 3]))
    print(keep({"a": 1, "b": [True, None], "c": 2.5, "d": "é"}))
    print(size(keep({"a": 1, "b": 2})), size("héllo"), size([]))
    data = keep({"name": "pen", "tags": ["x", "y"], "price": 1.5})
    print(data["name"], data["price"], data["tags"][1], data["tags"][-1])
    print("tags" in data, "color" in data, "x" in data["tags"], 1 in data["tags"])
    name: str = data["name"]
    tags: list[str] = data["tags"]
    price: float = data["price"]
    print(name, tags, price)
    print(data.get("color") is None, data.get("name") is None, data.get("color", "none"))
    print(list(data.keys()), len(data))
    print(describe({"name": "cup", "tags": ["a", "b", "c"]}))
    print(data == keep({"name": "pen", "tags": ["x", "y"], "price": 1.5}), data == keep(1), keep(1) == 1.0)
    if keep([]):
        print("empty list is true")
    else:
        print("empty list is false")
    if keep("a"):
        print("text is true")
    try:
        print(data["missing"])
    except KeyError as e:
        print("KeyError", e)
    try:
        print(data["tags"][5])
    except IndexError as e:
        print("IndexError", e)
    try:
        print(size(5))
    except TypeError as e:
        print("TypeError", e)


if __name__ == "__main__":
    main()
