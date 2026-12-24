import math
import os
import re
import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path


def each(texts: list[str], f: Callable[[str], str]) -> list[str]:
    return [f(t) for t in texts]


def when(text: str, f: Callable[[str], date]) -> str:
    return str(f(text).year)


def number(x: float, f: Callable[[float], float]) -> float:
    return f(x)


def main() -> None:
    print(when("2020-01-02", date.fromisoformat))
    print(number(4.0, math.sqrt), number(2.5, abs))
    print(each(["a/b", "c.d"], os.path.basename))
    table: dict[str, Callable[[str], float]] = {"f": float, "d": lambda s: float(Decimal(s))}
    print(table["f"]("1.5"), table["d"]("2.5"))
    print("|".join(map(re.escape, ["a.b", "c+"])), each(["a.b"], re.escape))
    f: Callable[[str], Path] = Path
    print(f("a").name, sorted(["bb", "a"], key=os.path.basename), list(map(Decimal, ["1.50", "2"])))
    rows: dict[str, Callable[[str], Decimal]] = {"x": Decimal, "y": Decimal}
    clock: Callable[[], float] = time.time
    print(clock() > 0, [parse("1.0") for parse in rows.values()], max([1.5, -3.0], key=math.fabs))


if __name__ == "__main__":
    main()
