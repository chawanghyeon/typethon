import json
from typing import Any

from typethon import inout


def shown(x: Any) -> str:  # noqa: ANN401
    if isinstance(x, tuple):
        return f"tuple of {len(x)}: {x!r}"
    if isinstance(x, (list, dict)):
        return f"table of {len(x)}: {x}"
    return f"plain {x!r}"


def named(x: Any) -> str:  # noqa: ANN401
    match x:
        case tuple():
            return "tuple"
        case list():
            return "list"
        case dict():
            return "dict"
        case _:
            return "other"


def tried(x: inout[Any], how: str) -> None:
    try:
        if how == "set":
            x[0] = 1
        elif how == "del":
            del x[0]
        elif how == "append":
            x.append(1)
        elif how == "pop":
            print(x.pop(0))
        elif how == "sort":
            print(x < [1])
        elif how == "name":
            print(x["a"])
        else:
            print(x[9])
    except (TypeError, AttributeError, IndexError) as e:
        print(type(e).__name__, e)


def pairs(rows: Any) -> dict[str, Any]:  # noqa: ANN401
    made: dict[str, Any] = {}
    for name, value in rows:
        made[name] = value
    return made


def main() -> None:
    values: list[Any] = [(), (1,), (1, "a", None), [(1, 2), (3, 4)], {"k": (1, [2, (3,)])}, [1], "t"]
    for v in values:
        print(shown(v), named(v), type(v).__name__, bool(v))
    row: Any = ("a", 1.5, [1, 2])
    for how in ("set", "del", "append", "pop", "sort", "name", "index"):
        tried(row, how)
    print(row[0], row[-1], row[1:], row[:0], len(row), 1.5 in row, row.count("a"))
    print(row == ("a", 1.5, [1, 2]), row == ["a", 1.5, [1, 2]], row[2] == [1, 2])
    first, second, third = row
    print(first, second, third)
    print(json.dumps(row), json.dumps({"r": row}, indent=1))
    print(pairs([("x", 1), ("y", (2, 3))]), pairs((("z", None),)))
    numbers: tuple[int, ...] = (1, 2, 3)
    kept: Any = numbers
    print(kept, shown(kept), [n for n in kept])
    data: Any = {"rows": []}
    data["rows"].append(("a", 1))
    data["rows"].append(("b", 2))
    print(data, data["rows"][1][0], sorted(str(r) for r in data["rows"]))
    name: str = data["rows"][0][0]
    print(name.upper())
    data["rows"][0] = (1, [2])
    data["rows"][0][1].append(3)
    print(data)


if __name__ == "__main__":
    main()
