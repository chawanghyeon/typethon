from typing import Any

from typethon import inout


def picked(name: str, first: str | None, second: str | None) -> bool:
    return name in (first, second, "both", None)


def kind(x: str | None) -> str:
    if x in ("a", None):
        return "a or none"
    return "other" if x not in {"b", None} else "b"


def next_name(names: inout[list[str]]) -> str:
    print("next")
    return names.pop()


def rated(rating: Any) -> bool:  # noqa: ANN401
    return rating not in ("good", "bad", None)


def main() -> None:
    print(picked("x", None, "x"), picked("x", None, None), picked("both", "x", None))
    print(kind("a"), kind(None), kind("b"), kind("c"))
    limit: int | None = None
    print(3 in [limit, 3], 3 not in [limit, 4], 0 in (limit, 0))
    names = ["a", "b"]
    print(next_name(names) in (None, "b"), next_name(names) in ("c", None))
    print(rated("good"), rated(None), rated("fine"), rated(3))


if __name__ == "__main__":
    main()
