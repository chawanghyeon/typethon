from dataclasses import dataclass
from typing import NamedTuple


@dataclass
class Room:
    wide: int
    walls: set

    @classmethod
    def read(cls, rows):
        walls = set()
        for r, row in enumerate(rows):
            for c, letter in enumerate(row):
                if letter == "#":
                    walls.add((r, c))
        return cls(len(rows[0]), walls)

    def free(self, place):
        return place not in self.walls


@dataclass
class Crew:
    names: list
    ages: dict


class Deadline(NamedTuple):
    day: int
    why: list


def due(day):
    why = []
    if day > 3:
        why.append("late")
    return Deadline(day, why + ["x"])


def main():
    print(Room.read(["#.", ".#"]).free((0, 0)))
    d = due(4)
    print(d.day, d.why or "")
    names = set()
    names.add("a")
    crew = Crew(sorted(names), ages={"a": 3})
    print(crew.names, crew.ages)


if __name__ == "__main__":
    main()
