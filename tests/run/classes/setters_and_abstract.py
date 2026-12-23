from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol, Self

from typethon import inout


class Gauge(ABC):
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.raw: int = 1

    @property
    @abstractmethod
    def level(self) -> int: ...

    @property
    def scaled(self) -> int:
        return self.raw * 10

    @scaled.setter
    def scaled(self, value: int) -> None:
        if value < 0:
            raise ValueError(f"{self.name} got {value}")
        self.raw = value // 10

    def reset(self: inout[Self]) -> None:
        self.scaled = 70

    def __str__(self) -> str:
        return f"{self.name}={self.level}"


class Plain(Gauge):
    @property
    def level(self) -> int:
        return self.raw


class Loud(Gauge):
    @property
    def level(self) -> int:
        return self.raw * 2

    @property
    def scaled(self) -> int:
        return self.raw * 100

    @scaled.setter
    def scaled(self, value: int) -> None:
        self.raw = value // 100


@dataclass
class Holder:
    gauge: Plain
    tags: list[str]


class Named(Protocol):
    @property
    def level(self) -> int: ...


def set_all(gauges: inout[list[Gauge]], value: int) -> None:
    for i in range(len(gauges)):
        gauges[i].scaled = value


def level_of(x: Named) -> int:
    return x.level


def main() -> None:
    gauges: list[Gauge] = [Plain("a"), Loud("b")]
    set_all(gauges, 500)
    print([g.level for g in gauges], [str(g) for g in gauges], [g.scaled for g in gauges])
    p = Plain("p")
    p.reset()
    p.scaled = p.scaled + 30
    print(p, p.raw, level_of(p), level_of(Loud("z")))
    try:
        p.scaled = -1
    except ValueError as e:
        print(e, p.raw)
    h = Holder(Plain("h"), ["t"])
    h.gauge.scaled = 40
    print(h.gauge, h.tags)


if __name__ == "__main__":
    main()
