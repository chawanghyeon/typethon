import json
from typing import Any


def fresh(rows: list[Any]) -> list[str]:
    seen = set()
    kept = []
    for row in rows:
        if row["id"] in seen:
            continue
        name: str = row["id"]
        seen.add(name)
        kept.append(name)
    return kept


def main() -> None:
    rows: list[Any] = json.loads(
        '[{"id": "a", "n": 1}, {"id": "b", "n": 2.0}, {"id": "a", "n": true}, {"id": null, "n": 7}]'
    )
    names = {"a", "c"}
    counts = {"a": 1}
    numbers = {1, 2}
    for row in rows:
        print(row["id"] in names, row["id"] not in names, row["id"] in counts, row["id"] in {"b", "d"})
        print(row["n"] in numbers, row["n"] not in numbers, row["n"] in {1: "x"})
        kind = "auto" if row["id"] in names and row["n"] not in numbers else "made"
        print(kind, row.get("no") in names)
    print(fresh(rows[:3]))
    for held in ("[1]", "{}", "1.5"):
        value: Any = json.loads(held)
        try:
            print(value in names)
        except TypeError:
            print("unhashable")


if __name__ == "__main__":
    main()
