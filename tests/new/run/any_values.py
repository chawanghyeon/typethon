import copy
from collections.abc import Mapping, Sequence
from typing import Any


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


def kind(value: Any) -> str:
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "flag"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"number {value + 1}"
    if isinstance(value, str):
        return "text " + value.upper()
    if isinstance(value, Mapping):
        return f"table {sorted(value)}"
    if isinstance(value, Sequence):
        return f"rows {len(value)}"
    return "other"


def total(table: dict[str, Any] | None) -> int:
    count: int = (table or {}).get("count", 0)
    return count


def labels(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"role": "system"}] + copy.deepcopy(rows)


def size(value: str | list[int] | tuple[int, int]) -> int:
    return len(value)


def main() -> None:
    values: list[Any] = [None, True, 1, 2.5, "a", [1, "b"], {"k": [1]}]
    print([kind(value) for value in values])
    print(values, len(values), values[5][1], values[6]["k"][0])
    print([type(value).__name__ for value in values], type(values[2]) in (int, str), type(values[4]))
    table: dict[str, Any] = {"count": 3, "deep": {"list": [1, 2]}}
    table["deep"]["list"].append(3)
    table["deep"]["more"] = {"x": None}
    table.update(name="n", last=2)
    print(table, total(table), total(None), "count" in table, table["deep"] == {"list": [1, 2, 3]})
    for key, value in table["deep"].items():
        print(key, value)
    print(labels([{"n": 1}]), dict(table["deep"]), list(reversed(table["deep"]["list"])))
    print(size("abc"), size([1]), size((1, 2)), table["count"] not in (3, None), table["name"] in ("n", None))
    rows = [{"t": 1}, {"t": "b"}]
    print(rows, [row["t"] for row in rows])


if __name__ == "__main__":
    main()
