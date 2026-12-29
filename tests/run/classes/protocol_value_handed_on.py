from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Request:
    ms: int


class Objective(Protocol):
    def counts(self, r: Request) -> bool: ...


@dataclass(frozen=True)
class Fast:
    limit: int

    def counts(self, r: Request) -> bool:
        return r.ms < self.limit


@dataclass(frozen=True)
class Slow:
    limit: int

    def counts(self, r: Request) -> bool:
        return r.ms >= self.limit


def tally(objective: Objective, requests: list[Request]) -> int:
    counted = [r for r in requests if objective.counts(r)]
    return len(counted)


def burn(objective: Objective, requests: list[Request]) -> int:
    return tally(objective, requests) * 2


def main() -> None:
    rows = [Request(1), Request(5), Request(9)]
    objectives: list[Objective] = [Fast(4), Slow(4)]
    for o in objectives:
        print(tally(o, rows), burn(o, rows))


if __name__ == "__main__":
    main()
