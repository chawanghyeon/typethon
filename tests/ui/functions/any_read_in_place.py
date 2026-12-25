import json
from typing import Any


def cheap(rows: list[Any], limit: float) -> list[Any]:
    return [row for row in rows if row["price"] <= limit]


def level(row: Any, found: bool) -> str:
    if found:
        return "found"
    elif row["n"] > 1.5:
        return "high"
    return "low"


def total(rows: list[Any]) -> float:
    added = 0.0
    for row in rows:
        added += row["price"]
    return added


def main() -> None:
    rows: list[Any] = json.loads('[{"price": 1.5, "n": 2.5}, {"price": 4.0, "n": 0.5}]')
    print(len(cheap(rows, 2.0)), level(rows[0], False), total(rows))


if __name__ == "__main__":
    main()
