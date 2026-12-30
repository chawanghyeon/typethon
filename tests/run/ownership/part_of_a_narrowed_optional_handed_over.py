from __future__ import annotations

from dataclasses import dataclass

from typethon import own


@dataclass
class Part:
    names: list[str]


@dataclass
class Pair:
    left: Part
    right: Part
    more: Pair | None = None


def eat(p: own[Part]) -> int:
    p.names.append("e")
    return len(p.names)


def get(n: int) -> Pair | None:
    return Pair(Part(["a"] * n), Part(["b"])) if n else None


def call(p: own[Pair | None]) -> int:
    if p is None:
        return -1
    return eat(p.left)


def shown(n: int) -> list[Part]:
    p = get(n)
    if p is None:
        return []
    return [p.right]


def loop(k: int) -> list[Part]:
    out: list[Part] = []
    for n in range(k):
        p = get(n)
        if p is None:
            continue
        out.append(p.left)
    return out


def tupled(p: own[Pair | None]) -> tuple[Part, int]:
    if p is None:
        return Part([]), 0
    if len(p.left.names) > 1:
        p.left.names.append("k")
        return p.left, 1
    p.right = Part(["new"])
    return p.right, 2


def failing(p: own[Pair | None], text: str) -> Part:
    if p is None:
        raise ValueError("none")
    n = int(text)
    p.left.names.append(str(n))
    return p.left


def main() -> None:
    print(call(None), call(Pair(Part(["q"]), Part(["r"]))))
    print(shown(0), shown(2), loop(4))
    print(tupled(None), tupled(Pair(Part(["q"]), Part(["r"]))), tupled(Pair(Part(["q", "w"]), Part(["r"]))))
    for text in ["4", "x"]:
        try:
            print(failing(Pair(Part(["q"]), Part(["r"]), Pair(Part(["1"]), Part(["2"]))), text))
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
