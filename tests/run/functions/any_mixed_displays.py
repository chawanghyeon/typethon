from __future__ import annotations

from typing import Any


def show(value: Any) -> None:
    print(value)


def main() -> None:
    n, q = 3, "text"
    results = {"item_id": n}
    results.update({"q": q})
    print(results)
    mixed = {"a": n, "b": q, "c": [1, "x"], "d": None, "e": {"f": 1.5}}
    print(mixed, len(mixed))
    mixed["g"] = True
    show(mixed)
    rows = [{"name": "a"}, {"name": 2}]
    print(rows)


if __name__ == "__main__":
    main()
