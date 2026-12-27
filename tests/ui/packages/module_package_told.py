import numpy as np
import tinypkg
import typedpkg
from typedpkg import Tag, pick
from typedpkg.shapes import unit


def missing(text: str) -> int:
    n = typedpkg.count(text)
    found = typedpkg.found(text, "a")
    table = typedpkg.table(text)
    whole = pick([1, 2])
    one = pick([1, 2], 0)
    label = unit().grown(2.0).label()
    area = typedpkg.Circle(1.0).area
    letter = unit()[0]
    limit = typedpkg.LIMIT
    print(found, table, whole, one, label, area, letter)
    return n + limit


def not_told(text: str) -> None:
    a = typedpkg.loose(text)
    b = typedpkg.unit()
    c = tinypkg.add(1)
    d = [typedpkg.words(text)]
    print(a, b, c, d)


def wrong(text: str) -> list[int]:
    n: str = typedpkg.count(text)
    s: str = Tag("a")
    x: float = unit()
    y: float = typedpkg.count(text)
    z: int = typedpkg.unit()
    m: float = np.mean([1.0, 2.0])
    print(n, s, x, y, z, m)
    return typedpkg.words(text)


def right(text: str) -> None:
    n: int = typedpkg.count(text, "a")
    area: float = typedpkg.unit().area
    x: str = typedpkg.loose(text)
    y: int = tinypkg.add(1)
    letter: str = typedpkg.found(text, text)
    total: int = typedpkg.unit().area
    print(n, area, x, y, letter, total)
