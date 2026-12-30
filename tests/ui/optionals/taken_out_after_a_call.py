from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Wagon:
    number: int
    behind: Wagon | None = None


def drop(at: inout[Wagon]) -> None:
    at.behind = None


def cut(at: inout[Wagon]) -> int:
    if at.behind is not None:
        drop(at)
        found, at.behind = at.behind, None
        return found.number
    return 0


def main() -> None:
    print(cut(Wagon(1, Wagon(2))))


if __name__ == "__main__":
    main()
