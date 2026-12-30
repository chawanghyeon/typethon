from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Leaf:
    tags: list[str] = field(default_factory=list)


@dataclass
class Fork:
    left: Leaf | Fork
    right: Leaf | Fork


def join(n: int, x: Leaf | Fork | None, y: int | str | None) -> str:
    if n > 1:
        y = 4
    elif y is None:
        y = "q"
    if isinstance(x, Leaf):
        kind = "leaf"
    elif x is None:
        return f"none {y}"
    else:
        kind = "fork"
    return kind + str(y) + str(x is None) + str(isinstance(x, Fork))


def loop(items: list[int | str | None]) -> list[str]:
    out: list[str] = []
    last: int | str | None = None
    for item in items:
        if item is None:
            if last is None:
                last = 0
            else:
                last = str(last)
            out.append(f"{last!r}")
            continue
        last = item
    if last is None:
        last = "never"
    out.append(last if isinstance(last, str) else str(last + 1))
    return out


def tried(text: str) -> str:
    got: int | str | None = None
    try:
        got = int(text)
    except ValueError:
        got = text
    if isinstance(got, int):
        return str(got + 1)
    return got.upper()


def main() -> None:
    print(join(0, None, None), join(2, Leaf(), None), join(0, Fork(Leaf(), Leaf()), 7), join(1, Leaf(), "s"))
    print(loop([None, None, 3, None, "x", None]), loop([]), loop([4]))
    print(tried("4"), tried("ab"))


if __name__ == "__main__":
    main()
