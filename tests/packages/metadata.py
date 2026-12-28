from typing import Annotated

import tinypkg
from tinypkg import App, Mark, mark_of, same

RATE = Mark("rate")
_HIDDEN = Mark("hidden")
WRAPPED = Mark(RATE)

Size = Annotated[int, _HIDDEN]
Part = Annotated[int, WRAPPED]

app = App("metadata")


@app.command("one")
def one(rate: Annotated[float, RATE], size: Size = 1) -> float:
    return rate * size


@app.note
def two(rate: Annotated[float, RATE], size: Size = 2, part: Part = 3) -> float:
    return rate + size + part


def three(size: "Size") -> Size:
    return size + 1


def main() -> None:
    print(tinypkg.hint(two, "rate"), tinypkg.hint(two, "size"), tinypkg.hint(two, "part"), tinypkg.hint(three, "size"))
    kept: list[bool] = [
        same(mark_of(two, "rate"), RATE),
        same(mark_of(two, "part"), WRAPPED),
        same(mark_of(two, "size"), mark_of(three, "size")),
        same(mark_of(three, "return"), _HIDDEN),
    ]
    print(kept)
    called: float = two(1.0)
    print(called, three(4))
    shown: list[str] = app.shown()
    print(shown)
    total: float = app.run("one", 2.5, 2)
    print(total)


if __name__ == "__main__":
    main()
