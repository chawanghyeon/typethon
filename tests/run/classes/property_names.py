from dataclasses import dataclass
from enum import Enum


class Color(Enum):
    RED = 1


@dataclass
class Team:
    members: list[str]

    @property
    def count(self) -> int:
        print("count")
        return len(self.members)

    @property
    def name(self) -> str:
        return "+".join(self.members)

    @property
    def items(self) -> list[int]:
        print("items")
        return [len(m) for m in self.members]


@dataclass
class Big(Team):
    @property
    def count(self) -> int:
        return 100


@dataclass
class Item:
    name: str
    count: int


def show(t: Team) -> None:
    print(t.count, t.name, max(t.items, key=lambda n: -n), sorted(t.items, key=lambda n: -n))


def main() -> None:
    xs = [1, 1, 2]
    item = Item("pen", 2)
    item.count += xs.count(1)
    item.name += "!"
    print(Color.RED.name, item, [k for k, _ in {"a": 1}.items()])
    show(Team(["ab", "c"]))
    show(Big(["ab", "c"]))
    team = Team(["x"])
    for n in team.items:
        print(n)
    match team.count:
        case 1:
            print("one", team.name[0], team.items[0], f"{team.name}")
        case _:
            print("many")


if __name__ == "__main__":
    main()
