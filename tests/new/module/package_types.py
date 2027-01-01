from typing import Any

import numpy as np
import tinypkg


def wrong() -> int:
    return np.float64(2.5)


def whole() -> int:
    return np.int64(3)


def flag() -> bool:
    return np.int64(1)


def maybe(n: int) -> str:
    found: int | str | None = np.array((None, 7, "text", 2.5), dtype="object")[n]
    return f"{found!r}"


def rows() -> str:
    table: list[tuple[int, float]] = np.array([(1, 2.5)], dtype="i8,f8").tolist()
    return str(table)


def parts() -> str:
    both: tuple[int, int] = np.zeros((2, 3, 4)).shape
    return str(both)


def swallowed() -> int:
    with tinypkg.guard("hides", ValueError):
        return int(np.array([1, 2]).reshape(3).sum())


def boxed() -> str:
    one: Any = tinypkg.box(1)
    return str(one)


def keyed() -> str:
    both: Any = tinypkg.table().__class__([(1, 2)])
    return str(both)
