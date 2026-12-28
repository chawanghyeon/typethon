from typing import NamedTuple

from typethon import own


class Bag:
    def __init__(self, names: own[list[str]]) -> None:
        self.names: list[str] = names

    def items(self) -> list[tuple[str, int]]:
        return [(name, len(name)) for name in sorted(self.names)]


class Line(NamedTuple):
    held: Bag
    note: str


class Shelf:
    def __init__(self) -> None:
        self.held: dict[str, int] = {"z": 1, "y": 2}

    def shown(self) -> list[str]:
        return [name + str(count) for name, count in self.held.items()]


class Store:
    def __init__(self) -> None:
        self.data: dict[str, int] = {"z": 1, "y": 2}

    def shown(self) -> list[str]:
        table = self.data
        return [f"{i}{name}{count}" for i, (name, count) in enumerate(table.items())]


def listed(line: Line) -> list[str]:
    found = [f"{i}{name}{count}" for i, (name, count) in enumerate(line.held.items())]
    for pair in line.held.items():
        found.append(pair[0] + str(pair[1]))
    return found


def main() -> None:
    line = Line(Bag(["fig", "apple", "kiwi"]), "n")
    print(line.note, listed(line))
    print(Shelf().shown(), Store().shown())


if __name__ == "__main__":
    main()
