from dataclasses import dataclass
from pathlib import Path
from pprint import pformat
from typing import NamedTuple, TypeVar

T = TypeVar("T")


@dataclass
class A:
    path: Path
    n: int


@dataclass
class B:
    a: A
    paths: list[Path]
    other: Path | None = None


class P(NamedTuple):
    where: Path
    name: str


def shown(x: T) -> str:
    return repr(x)


def compared() -> None:
    ps = [Path("a"), Path("b")]
    print(ps == [Path("a"), Path("b")], Path("a") in ps, ps.index(Path("b")), ps.count(Path("a")))
    d = {Path("a"): 1}
    print(d[Path("a")], Path("a") in d, d.get(Path("z")), sorted(ps), max(ps), ["a"] == ["a"])
    print({str(p): p for p in ps}, Path("a") if d else Path("b"))
    ps.append(Path("c"))
    ps.remove(Path("a"))
    print(ps)


def main() -> None:
    compared()
    a = A(Path("a//b'c"), 1)
    print(a, repr(Path("x")), f"{Path('y')!r} {a}")
    print([Path("a"), Path("b")], ["a"], {"k": Path("v")}, {Path("k"): "v"}, {"k": "v"})
    print((Path("a"), "a"), ("a", "a"), {Path("s")}, {"s"}, [[Path("d")]], [["d"]])
    b = B(a, [Path("q")], Path("z"))
    print(b, str(b))
    a = A(Path("z"), 2)
    maybe: Path | None = Path("m") if b.paths else None
    print(maybe, [maybe], P(Path("w"), "n"), str([Path("i")]), f"{[Path('i')]}")
    text: str | None = "m" if b.paths else None
    print(text, [text])
    many: tuple[Path, ...] = tuple(Path(x) for x in "ab")
    print(many, frozenset({Path("f")}))
    one: Path | int = Path("o") if b.paths else 1
    print(one, [one])
    print("%r %s" % (Path("t"), Path("t")), "{!r}".format(Path("t")))  # noqa: UP031
    print(shown("g"), shown(Path("g")), shown([Path("g")]), shown(["g"]))
    print(pformat(a), pformat([Path("pp")]))


if __name__ == "__main__":
    main()
