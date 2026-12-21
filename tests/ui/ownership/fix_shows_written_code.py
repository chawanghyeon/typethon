from dataclasses import dataclass

from typethon import own


@dataclass
class P:
    n: int


@dataclass
class Team:
    size: int

    @property
    def rows(self) -> list[list[int]]:
        return [[self.size]]


def take(p: own[P]) -> None:
    print(p)


def largest(xs: list[P]) -> None:
    take(max(xs, key=lambda p: p.n))


def rows(team: Team) -> None:
    print(team.rows.copy())


def main() -> None:
    largest([P(1), P(2)])
    rows(Team(3))


if __name__ == "__main__":
    main()
