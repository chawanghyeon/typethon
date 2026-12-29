import json
from typing import Any


def names(rows: list[dict[str, Any]]) -> list[str]:
    return [r["h"] for r in rows]


def shown(rows: list[dict[str, Any]]) -> list[str]:
    return [rows[0]["h"], rows[1]["h"]]


def table(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {r["h"]: r["n"] for r in rows}


def unique(rows: list[dict[str, Any]]) -> set[str]:
    return {r["h"] for r in rows}


def main() -> None:
    rows: list[dict[str, Any]] = json.loads('[{"h": "a", "n": 1}, {"h": "b", "n": 2}]')
    a: list[str] = [r["h"] for r in rows]
    b: list[str] = [rows[0]["h"], "z"]
    c: set[str] = {rows[0]["h"]}
    d: dict[str, int] = {"q": rows[0]["n"]}
    e: list[tuple[str, int]] = [(r["h"], r["n"]) for r in rows]
    f: dict[str, str] = {r["h"]: r["h"] for r in rows}
    g: list[str | None] = [r["h"] for r in rows]
    print(f, g)
    print(a, b, c, d, e, names(rows), shown(rows), table(rows), sorted(unique(rows)))


if __name__ == "__main__":
    main()
