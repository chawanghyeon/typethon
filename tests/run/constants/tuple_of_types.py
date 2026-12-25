from typing import Any, Final

NUMBERS = (int, float)
SCALARS: Final[tuple[type, ...]] = (str, bool, int, float)
SIMPLE = (NUMBERS, str)
BAD_INPUT = (ValueError, KeyError)


def kind(value: Any) -> str:  # noqa: ANN401
    if isinstance(value, NUMBERS):
        return "number"
    if isinstance(value, SCALARS):
        return "scalar"
    return "other"


def simple(value: Any) -> bool:  # noqa: ANN401
    return isinstance(value, SIMPLE)


def read(table: dict[str, str], key: str) -> int:
    try:
        return int(table[key])
    except BAD_INPUT as e:
        print("bad", e)
        return 0


def main() -> None:
    values: list[Any] = [1, 2.5, "a", [1], {"k": 1}]
    for value in values:
        print(kind(value), simple(value))
    table = {"a": "1", "b": "x"}
    print(read(table, "a"), read(table, "b"), read(table, "c"))


if __name__ == "__main__":
    main()
