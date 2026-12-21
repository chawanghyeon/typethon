from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Shape:
    size: int


@dataclass
class Square(Shape):
    pass


@dataclass
class Settings:
    values: dict[str, str]


def defaults() -> dict[str, list[int]]:
    return {"a": [1], "z": []}


def main() -> None:
    d = {"a": 1, "b": 2}
    more = {"b": 20, "c": 30}
    d.update(more)
    d.update({"d": len(d), "a": d["b"]})
    d.update({k + k: v * 2 for k, v in d.items()})
    d.update({})
    d.update(d)
    more["b"] = 0
    print(d, more, len(d))
    d.pop("b")
    d.update(more if len(d) > 3 else {"x": 1})
    print(d, more)

    s = Settings({"name": "x" * 20, "lang": "ko"})
    given = {"name": "y" * 20, "city": "Seoul"}
    s.values.update(given)
    given["name"] += "!"
    print(s, given)

    lists = {"a": [0, 0], "b": [2]}
    lists.update(defaults())
    lists.update({"c": lists["b"] + [3]})
    lists["a"].append(5)
    print(lists)

    shapes: dict[int, Shape] = {1: Shape(1)}
    shapes.update({1: Square(2), 2: Square(3)})
    print(shapes)

    big: dict[int, int] = {}
    for i in range(50):
        big.update({i: i, i // 2: -i})
    print(big)

    by_name = {"m": {"k": 1}}
    by_name["m"].update({"j": 2})
    for inner in by_name.values():
        inner.update({"i": 3})
    print(by_name)


if __name__ == "__main__":
    main()
