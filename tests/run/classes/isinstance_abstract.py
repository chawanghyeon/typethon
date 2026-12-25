from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def kind(x: Any) -> str:  # noqa: ANN401
    if isinstance(x, Mapping):
        return f"map{sorted(x)}"
    if isinstance(x, (str, int)):
        return "text"
    if isinstance(x, Sequence):
        return f"list{len(x)}"
    return "no"


def part(x: dict[str, int] | list[int] | None) -> int:
    if isinstance(x, Mapping):
        return x["a"]
    if isinstance(x, Sequence):
        return x[0]
    return 0


def main() -> None:
    print(kind({"a": 1}), kind("a"), kind([1, 2]), kind(None))
    print(part({"a": 4}), part([7]), part(None))
    v: Any = 3
    print(isinstance(v, Iterable))


if __name__ == "__main__":
    main()
