import json
from typing import Any, Literal


def main() -> None:
    a: list[int | str | None] = [1, "é\n", None]
    b: dict[str, int | float | list[int | str]] = {"a": 1, "b": 2.5, "c": [1, "x"]}
    c: tuple[int, str, float | None] = (1, "a", None)
    d: dict[str, tuple[int, int | bool]] = {"k": (1, True)}
    e: list[Literal["u", "v"] | int] = ["u", 3]
    print(json.dumps(a), json.dumps(b), json.dumps(c), json.dumps(d), json.dumps(e))
    print(json.dumps({"rows": a}, indent=2, sort_keys=True))
    x: Any = b
    print(x, x["c"][1])


if __name__ == "__main__":
    main()
