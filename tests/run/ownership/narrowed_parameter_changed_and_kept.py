from __future__ import annotations

from dataclasses import dataclass, field

from typethon import own


@dataclass
class Leaf:
    names: list[str] = field(default_factory=list)


@dataclass
class Twig:
    tags: list[str]
    leaf: Leaf | None = None
    n: int = 0


def grow(x: own[Leaf | Twig], more: list[str]) -> tuple[Leaf | Twig, int]:
    if isinstance(x, Leaf):
        if len(more) > 2:
            return Leaf(["new"]), 1
        x.names = more.copy()
        return x, 2
    x.tags = [*x.tags, "t"]
    x.leaf = Leaf(more.copy())
    if x.leaf is not None:
        x.leaf.names = [str(len(more))]
    return x, 3


def late(x: own[Twig | None], more: list[str]) -> Twig:
    if x is None:
        x = Twig(["made"])
    else:
        x.tags = more.copy()
        if len(more) > 1:
            x.leaf = Leaf([str(int(m)) for m in more])
    return x


@dataclass
class Box:
    twig: Twig | None = None


def inside(box: own[Box], tag: str) -> Box:
    if box.twig is not None:
        box.twig.tags = [tag]
        if tag == "drop":
            return Box()
    return box


def main() -> None:
    print(grow(Leaf(["a"]), ["b"]), grow(Leaf(["a"]), ["1", "2", "3"]), grow(Twig(["q"]), ["z"]))
    print(late(None, []), late(Twig(["a"]), ["5"]), late(Twig(["a"]), ["5", "6"]))
    try:
        late(Twig(["a"], Leaf(["k"])), ["5", "x"])
    except ValueError as e:
        print(e)
    print(inside(Box(), "a"), inside(Box(Twig(["b"])), "c"), inside(Box(Twig(["b"], Leaf(["d"]))), "drop"))


if __name__ == "__main__":
    main()
