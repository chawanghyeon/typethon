import json
from typing import Any


def load() -> Any:
    return json.loads(
        '{"a": {"b": [1, 2, {"c": "T"}]}, "n": 3, "s": "Text", "z": null, "p": [[1, "q"], [2, "r"]], "f": "4"}'
    )


def table() -> dict[str, Any]:
    x: dict[str, Any] = load()
    return x


def opt(t: str | None) -> str:
    return t or "-"


def main() -> None:
    x = load()
    d = table()
    for k in ("s", "n", "f"):
        print(f"{x[k]:<10}|{x[k]:>6}|{d[k]!s:^9}|")
    print(f"{x['n']:05d} {x['n']:.2f} {d['s']:.2}")
    try:
        print(f"{x['a']:<5}")
    except TypeError as e:
        print(e)
    try:
        print(f"{x['z']:<5}")
    except TypeError as e:
        print(e)


if __name__ == "__main__":
    main()
