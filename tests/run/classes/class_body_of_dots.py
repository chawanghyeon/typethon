from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol, TypedDict

from pydantic import BaseModel


class Refusal(Exception): ...


class Coded(Refusal):
    """Holds a code."""

    ...


class Plain: ...


class Base(ABC):
    @abstractmethod
    def f(self) -> int: ...


class Shape(Base):
    def f(self) -> int:
        return 1


class Same(Shape): ...


@dataclass
class D:
    x: int = 1


@dataclass
class E(D): ...


class M(BaseModel):
    x: int = 2


class N(M): ...


class Empty(BaseModel): ...


class T(TypedDict):
    x: int


class U(T): ...


class P(Protocol): ...


def main() -> None:
    try:
        raise Coded("x")
    except Refusal as e:
        print(e, repr(e))
    Plain()
    print(Same().f(), E(), N(), Empty(), M())
    u: U = {"x": 3}
    print(u)


if __name__ == "__main__":
    main()
