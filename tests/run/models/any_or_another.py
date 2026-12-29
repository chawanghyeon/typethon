import json
from typing import Any


def size(s: str | None) -> int:
    return -1 if s is None else len(s)


def number(n: int) -> int:
    return n + 1


def share(n: float) -> float:
    return n / 2


def total(xs: list[int]) -> int:
    return sum(xs)


def first(d: dict[str, int]) -> list[str]:
    return list(d)


def value(v: Any, row: dict[str, Any], on: bool) -> None:
    print(size(v or "[4]"), size(v if on else "abc"), size(row["k"] or "ab"), size(row.get("k") or "abcde"))
    print(number(v or 4), number(row["k"] or 5), number(row.get("z", 0) or 7), number(3 if on else v or 8))
    print(share(v or 4.0), share(row["k"] or 2.5))
    print(total(v or [1, 2]), total(row["k"] or [3]), first(row["k"] or {"a": 1}))
    print(json.loads(row["k"] or "[]"), len(row["k"] or "abc"), ",".join(row["k"] or ["x", "y"]))
    s: str | None = row["k"] or "abc"
    t = f"{v or 'none'}" + str(row["k"] or "-") + (str(v) if on else "x")
    print(s, t, int(row["k"] or "12"), float(v or "1.5"))
    found: dict[str, int] = {"a": v or 1, "b": row["k"] or 2}
    items: list[str] = [v or "p", "q"]
    print(found, items, json.dumps({"a": str(v or "x"), "b": [str(row["k"] or 1)]}))


def main() -> None:
    value(None, {"k": None}, True) if len("a") == 2 else value(None, {"k": None}, False)


if __name__ == "__main__":
    main()
