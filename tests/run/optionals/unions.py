from dataclasses import dataclass

from typethon import own


@dataclass
class Point:
    x: int
    y: int


def describe(v: int | str) -> str:
    if isinstance(v, int):
        return f"int {v + 1}"
    return f"str {v.upper()}"


def size(v: int | str | list[int]) -> int:
    if isinstance(v, int):
        return v
    elif isinstance(v, str):
        return len(v)
    else:
        return len(v)


def label(v: str | Point | None) -> str:
    if v is None:
        return "none"
    if isinstance(v, Point):
        return f"point {v.x}"
    return v


def pick(flag: bool) -> int | str:
    if flag:
        return 7
    return "seven"


def grow(v: own[int | list[int]]) -> int | list[int]:
    if isinstance(v, list):
        v.append(len(v))
        return v
    return v * 2


def main() -> None:
    print(describe(3), describe("abc"))
    s = "hello"
    print(describe(s), s)
    print(size(4), size("four"), size([1, 2, 3]))
    print(label(None), label("x"), label(Point(1, 2)))
    values: list[int | str] = [1, "two", 3]
    values.append("four")
    print(values, len(values))
    print(values[1], pick(True), pick(False))
    print(values[0] == 1, values[1] == "two", 1 == values[0], values[0] == values[2], pick(True) != pick(False))
    v: int | str = 5
    v = "now a string"
    print(v, str(v), f"[{v}]", repr(v))
    w = v
    print(w, w == v)
    items: dict[str, int | str] = {"a": 1, "b": "B"}
    items["c"] = 3
    print(items, items["b"])
    pair: tuple[int | str, int] = ("x", 1)
    print(pair)
    if isinstance(v, str) and len(v) > 3:
        print("long", v)
    if not isinstance(v, int):
        print("not int", v.upper())
    print(grow(4), grow([5, 6]))
    maybe: int | str | None = None
    print(maybe)
    maybe = "set"
    if maybe is not None:
        print(maybe)
    print(1 in values, "four" in values, "five" in values, values[1] in values)
    print(values.index("four"), values.count(3))
    counts: dict[int | str, int] = {}
    keys: list[int | str] = [1, "a", 1, "b", "a", 1]
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    print(counts, counts[1], "a" in counts)
    seen: set[int | str] = {3, "c", 1, "a", 2, "b"}
    seen.add(-1)
    print(len(seen), 3 in seen, "z" in seen, -1 in seen, "c" in seen)
    cells: set[int | tuple[int, int]] = {5, (1, 2), 3, (0, 0), 40}
    cells.discard(3)
    print(cells)
    try:
        print(counts["missing"])
    except KeyError as error:
        print("missing key", error)
    copied = values.copy()
    copied[0] = "zero"
    print(copied, values)


if __name__ == "__main__":
    main()
