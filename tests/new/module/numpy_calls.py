import numpy as np
from math import floor
import os.path
from typethon import own


def _mean(values: own[list[float]]) -> float:
    made = np.array(values)
    return float(made.mean())


def small() -> int:
    return floor(3.7) + 1


def shown() -> str:
    a = np.arange(6)
    print(a, a[1:4], a.shape)
    return str(a * 2)


def total() -> str:
    out = 0
    for x in np.arange(5):
        n: int = x
        out += n
    return str(out)


def _split(path: str) -> tuple[str, str]:
    return os.path.split(path)


def words() -> str:
    parts = _split("a/b")
    return f"{parts[0]}-{parts[1]} {np.pi:.3f} {np.float64(2.5)!r}"


def caught() -> str:
    try:
        np.zeros(3).reshape(2, 2)
    except ValueError as e:
        return f"caught {e}"
    return "none"


def through() -> None:
    np.zeros(3)[7]


def more() -> str:
    a = np.array([[1, 2], [3, 4]])
    b = a @ a - 1
    if (a == b).any() or not (a < 100).all():
        return "odd"
    a += 1
    r = np.sum(a, axis=0, dtype="float64")
    d: list[float] = r.tolist()
    return f"{b} {a} {d} {-a} {a is None} {len(a)} {2 in a} {1 < a.max() < 9}"


def spread(n: int) -> str:
    args = [n, 3]
    return str(np.maximum(*args, **{'dtype': 'int32'}))


def mean() -> float:
    return _mean([1.0, 2.0])


def split(path: str) -> str:
    a, b = _split(path)
    return a + "," + b
