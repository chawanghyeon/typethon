import json
from collections.abc import Iterable, Sequence
from typing import Any

SORTS = ("a", "b")
NAMES = ["x", "y"]


def one(sorts: Sequence[str] = SORTS) -> str:
    return ",".join(sorts)


def two(sorts: Iterable[str] = ()) -> str:
    return ",".join(sorts)


def three(names: list[str] = ["z"]) -> str:  # noqa: B006
    return ",".join(names)


def four(names: Any = ["@all"]) -> str:  # noqa: ANN401, B006
    return json.dumps(names)


def five(names: list[str] = NAMES) -> str:
    return ",".join(names)


def six(table: dict[str, int] = {"a": 1}) -> int:  # noqa: B006
    return len(table)


def seven(names: Sequence[str] = ("a", "b")) -> int:
    return len(names)


def main() -> None:
    print(one(), two(), three(), four(), five(), six(), seven())
    print(one(["q"]), two(["q"]), three(["q"]), four(["q"]), five(["q"]), six({}), seven(["1"]))


if __name__ == "__main__":
    main()
