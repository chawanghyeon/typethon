from typing import Any


def shared(table: dict[str, Any]) -> None:
    part: Any = table["a"]
    try:
        part.append(2)
        print("changed", part)
    except TypeError as e:
        print(e)


def main() -> None:
    table: dict[str, Any] = {"n": 1, "xs": [1, "a", None], "a": [1]}
    count: int = table["n"]
    print(count + 1)
    try:
        name: str = table["n"]
        print(name)
    except ValueError as e:
        print(e)
    try:
        xs: list[int] = table["xs"]
        print(xs)
    except ValueError as e:
        print(e)
    maybe: int | None = table.get("none")
    print(maybe)
    shared(table)
    print(table["a"])


if __name__ == "__main__":
    main()
