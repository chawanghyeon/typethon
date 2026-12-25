from typing import Any


def by_name(rows: list[dict[str, Any]]) -> None:
    table = {r.get("name"): r for r in rows}
    names = {r["name"] for r in rows}
    print(table["a"], len(names))


def main() -> None:
    by_name([{"name": "a", "n": 1}, {"name": "b", "n": 2}])


if __name__ == "__main__":
    main()
