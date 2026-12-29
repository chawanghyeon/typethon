from __future__ import annotations

from typethon import inout


def a(d: inout[dict[str, list[int]]]) -> None:
    for k, v in sorted(d.items()):
        d["b"] = v.copy()
        print(k, v)


def b() -> list[list[int]]:
    out: list[list[int]] = []
    d = {"a": [1]}
    for k, v in sorted(d.items()):
        out.append(v)
        v.append(2)
    print(d)
    return out


def c() -> None:
    d = {"a": [1], "b": [0]}
    kept = sorted(d.items())
    d["a"].append(3)
    print(kept)


def e() -> list[tuple[str, list[int]]]:
    d = {"a": [1], "b": [0]}
    return sorted(d.items())


def f(xs: list[list[int]]) -> list[list[int]]:
    ys = sorted(xs)
    return ys


def g() -> None:
    xs = [[2], [1]]
    for x in sorted(xs):
        xs.append([3])
        print(x)


if __name__ == "__main__":
    print(b())
