import sys
from collections.abc import Callable
from functools import wraps
from typing import Annotated

import tinypkg
from tinypkg import App

LEAST = 2


def loud(f: Callable[[int], int]) -> Callable[[int], int]:
    @wraps(f)
    def inner(n: int) -> int:
        print("before", n)
        return f(n)

    return inner


app = App("one")
_other = tinypkg.App("two")


@app.command()
def plain(name: str, times: int = LEAST) -> list[str]:
    """Says a name.

    Twice.
    """
    return [name] * times


@app.command("second", hidden=True, pick=lambda: "it")
@app.command("first")
def both(d: dict[str, int], rate: float | None = None) -> int:
    global COUNTS
    COUNTS["both"] = len(d)
    return sum(d.values()) + int(rate or 0.0)


@app.homed()
def placed(n: int) -> int:
    return n


@app.note
@loud
def doubled(n: int) -> int:
    return n * 2


@_other.command()
def marked(n: Annotated[int, tinypkg.Mark("m")] = 3) -> None:
    if n < 0:
        raise tinypkg.CodedError("below", n)
    if n > 9:
        raise ValueError(str(n)) from KeyError("k")
    sys.stdout.write(f"{n} {Late(n).twice()}\n")


app.join(_other)


class Late:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def twice(self) -> int:
        return self.n * 2


COUNTS: dict[str, int] = {}


def failing(n: int) -> str:
    try:
        app.run("marked", n)
    except (tinypkg.CodedError, ValueError) as e:
        return f"{type(e).__name__} {e} {e.__cause__!r}"
    return "none"


def main() -> None:
    lines: list[str] = app.shown()
    for line in lines:
        print(line)
    said: list[str] = app.run("plain", "x")
    total: int = app.run("second", {"a": 1, "b": 2}, 1.5)
    last: int = doubled(4)
    print(said, total, last, COUNTS)
    plain("y", 1)
    print([failing(n) for n in (-1, 1, 10)])
