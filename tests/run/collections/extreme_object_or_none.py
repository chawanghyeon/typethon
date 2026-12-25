import copy
from dataclasses import dataclass


@dataclass
class P:
    name: str
    age: int


def oldest(people: list[P]) -> P | None:
    return copy.deepcopy(max((p for p in people if p.age > 2), key=lambda p: p.age, default=None))


def main() -> None:
    best = oldest([P("a", 3), P("b", 5)])
    print(best, oldest([]))


if __name__ == "__main__":
    main()
