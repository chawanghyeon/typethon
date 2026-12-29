from collections.abc import Iterator
from typing import Any, overload


class Row:
    def __init__(self, values: list[int]) -> None:
        self.values = values

    @overload
    def at(self, key: int) -> int: ...

    @overload
    def at(self, key: str) -> str: ...

    def at(self, key: int | str) -> int | str:
        if isinstance(key, int):
            return self.values[key]
        return f"{key}{len(self.values)}"

    def add(self, value: int) -> None:
        self.values.append(value)


@overload
def shown(value: int) -> str:
    """One number."""


@overload
def shown(value: None) -> None:
    pass


def shown(value: int | None) -> str | None:
    return None if value is None else str(value)


def steps(n: int) -> Iterator[Any]:
    yield from range(n)


def main() -> None:
    row = Row([1, 2])
    row.add(3)
    print(row.at(2), row.at("n"), shown(4), shown(None), list(steps(2)))


if __name__ == "__main__":
    main()
