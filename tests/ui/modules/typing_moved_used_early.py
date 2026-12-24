from __future__ import annotations

import typing
from typing import Any, Callable, Sequence as Items

Reader = Callable[[str], float]


def read(text: str, parse: Reader) -> float:
    return parse(text)


from collections.abc import Iterable  # noqa: E402


def total(texts: Iterable[str], parse: typing.Callable[[str], float]) -> float:
    return sum([read(text, parse) for text in texts])


def main() -> None:
    held: Any = 1
    print(total(["1.5", "2"], lambda text: float(text)), held)


if __name__ == "__main__":
    main()
