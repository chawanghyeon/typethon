from dataclasses import dataclass
from enum import Flag, auto
from typing import Self

from typethon import inout


class Perm(Flag):
    X = auto()
    W = auto()
    R = auto()
    RW = R | W
    ALL = R | W | X
    NONE = 0

    def readable(self) -> bool:
        return Perm.R in self

    def count(self) -> int:
        total = 0
        for _ in self:
            total += 1
        return total


class Mode(Flag):
    A = 1
    B = 2
    C = 8


@dataclass
class Doc:
    title: str
    perms: Perm

    def grant(self: inout[Self], extra: Perm) -> int:
        self.perms |= extra
        return self.perms.value


def names(p: Perm) -> list[str]:
    return [str(m) for m in p]


def main() -> None:
    rw = Perm.R | Perm.W
    print(rw, repr(rw), rw.value, rw.name)
    print(Perm.X | Perm.W, repr(Perm.X | Perm.W), (Perm.X | Perm.W).name)
    print(rw & Perm.W, rw ^ Perm.W, ~Perm.R, ~Perm.ALL, ~Perm.NONE)
    print(Perm.W in rw, Perm.X in rw, bool(Perm.NONE), bool(rw), rw.readable(), Perm.X.readable())
    print(Perm(3), Perm(0), Perm(7), Perm(-1), repr(Perm(0)), Perm.NONE.name)
    print([m.value for m in Perm], [m.value for m in rw], len(Perm), names(Perm.ALL), rw.count())
    flags = Perm.NONE
    flags |= Perm.X
    flags |= Perm.R
    flags &= ~Perm.X
    print(flags, flags == Perm.R, flags != Perm.X, flags == (Perm.X | Perm.R) ^ Perm.X)
    d = Doc("a", Perm.R)
    granted = d.grant(Perm.W)
    print(granted, d, d.perms == Perm.RW)
    print(Mode.A | Mode.C, ~Mode.A, Mode(10), Mode(0), [str(m) for m in Mode(11)])
    for bad in (16, 4, 5):
        try:
            print(Perm(bad), Mode(bad))
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
