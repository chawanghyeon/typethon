"""Functions that a package reads the signature of."""

from collections.abc import Callable
from typing import Annotated

import tinypkg
from tinypkg import App, Mark, mark_of, same

from typethon import inout, own

LEAST = 2
RATE = Mark("rate")
_HIDDEN = Mark("hidden")
LEVELS = ["low", "high"]

Level = Annotated[int, Mark("level")]
Size = Annotated[int, _HIDDEN]
Levels = list[Level]

app = App("one")


def double(n: int) -> int:
    "Twice \"n\"."
    return n * 2


def greet(name: str, times: int = LEAST, *rest: str, loud: bool = False, **more: int) -> str:
    """Says hello.

    Many times."""
    said = " ".join([f"hello {name}"] * times + list(rest))
    return (said.upper() if loud else said) + "".join(f" {k}={v}" for k, v in more.items())


def placed(a: int, b: float = 1.5, /, c: str = "ü", *, d: "Size" = 4, e: list[str] | None = None) -> str:
    return f"{a} {b} {c} {d} {e}"


def leveled(level: Level, note: Annotated[str, Mark(f"of {len(LEVELS)}")] = "x", many: Levels = [1, 2]) -> None:
    print("level", level, note, many)


def rated(rate: Annotated[float, RATE], size: Size = 1) -> Size:
    return int(rate) * size


def grown(xs: inout[list[int]], more: own[list[int]]) -> None:
    xs.extend(more)


@app.command(pick=lambda: "it")
@app.command("first")
def kept(name: str, times: int = LEAST) -> list[str]:
    """Says a name."""
    return [name] * times


@app.note
def noted(n: int) -> int:
    return n


def _adder(n: int) -> Callable[[int], int]:
    def add(m: int, k: int = 1) -> int:
        """Adds."""
        return m + n + k

    print(tinypkg.told(add), tinypkg.told(lambda a, b: n))
    return lambda m: add(m)


def main() -> None:
    told: list[str] = [tinypkg.told(one) for one in (1,) if one > 1]
    print(told)
    print(tinypkg.told(double), tinypkg.told(greet), sep="\n")
    print(tinypkg.told(placed), tinypkg.told(leveled), sep="\n")
    print(tinypkg.told(rated), tinypkg.told(lambda: 1), sep="\n")
    print(tinypkg.hint(placed, "d"), tinypkg.hint(rated, "rate"), tinypkg.hint(rated, "return"))
    print(same(mark_of(rated, "rate"), RATE), same(mark_of(rated, "size"), mark_of(placed, "d")))
    print(same(double, double), tinypkg.tagged(double), tinypkg.apply(placed, 1, 2.5, "x", d=3))
    print(tinypkg.apply(greet, "bob", 1, "and", "all", loud=True, x=1, y=2), tinypkg.apply(greet, "ann"))
    tinypkg.apply(grown, [1], [2])
    tinypkg.apply(leveled, 4, note="y")
    print(_adder(3)(4))
    print(app.shown())
    print(app.run("first", "z"), kept("w", 1), noted(3))
