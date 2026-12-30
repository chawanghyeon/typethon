from __future__ import annotations

from dataclasses import dataclass, field
from types import TracebackType
from typing import Self

from typethon import inout, own


class TooLate(Exception):
    def __init__(self, hours: int) -> None:
        super().__init__(f"{hours} hours late")
        self.hours: int = hours


@dataclass
class Base:
    name: str
    log: list[str] = field(default_factory=list)

    def __enter__(self: inout[Self]) -> Self:
        self.log.append(f"enter {self.name}")
        return self

    def __exit__(
        self: inout[Self], exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> bool:
        self.log.append(f"base {exc_type is not None}")
        return False


@dataclass
class Strict(Base):
    allowed: int = 2

    def __exit__(
        self: inout[Self], exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> bool:
        if exc_type is not None:
            assert exc is not None
            self.log.append(f"{type(exc).__name__} {exc}")
        if isinstance(exc, TooLate):
            return exc.hours <= self.allowed
        return False


@dataclass
class Closed(Base):
    pass


class Undo:
    def __init__(self, steps: own[list[int]]) -> None:
        self.steps: list[int] = steps
        self.reason: Exception | None = None

    def __enter__(self) -> Undo:
        return self

    def __exit__(self: inout[Undo], *args: object) -> None:
        if args[0] is not None:
            self.steps.clear()


class Wrap:
    def __enter__(self) -> None:
        return None

    def __exit__(self, kind: object, error: BaseException | None, tb: object) -> None:
        if isinstance(error, KeyError):
            raise ValueError(f"no key {error}") from error


def run(b: inout[Base], hours: int) -> str:
    with b as held:
        if hours:
            raise TooLate(hours)
        held.log.append("work")
        return "worked"
    return "swallowed"


def main() -> None:
    for hours in (0, 1, 5):
        s = Strict("s")
        try:
            print(run(s, hours))
        except TooLate as e:
            print("late", e.hours)
        print(s.log)
    c = Closed("c")
    try:
        with c, Strict("inner") as s:
            print(s.name)
            raise TooLate(1)
        print(c.log)
        with c:
            raise TooLate(9)
    except TooLate as e:
        print(e, c.log)
    u = Undo([1, 2])
    try:
        with u:
            u.steps.append(3)
            raise OSError("disk")
    except OSError:
        print(u.steps)
    try:
        with Wrap():
            raise KeyError("k")
    except ValueError as e:
        print(e, repr(e.__cause__), repr(e.__context__))
    with Strict("a"), Strict("b") as b:
        for i in range(3):
            if i == 1:
                raise TooLate(2)
            print(i, b.log)


if __name__ == "__main__":
    main()
