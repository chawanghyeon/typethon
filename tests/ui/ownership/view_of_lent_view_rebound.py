from dataclasses import dataclass

from typethon import borrow


@dataclass
class Person:
    name: str
    age: int


def whole(people: list[Person]) -> borrow[list[Person]]:
    return people


def displayed(people: list[Person]) -> None:
    chosen = [p for p in people if p.age > 35]
    held = whole(chosen)
    groups = [held]
    chosen = [p for p in people if p.age < 35]
    print(groups[0][0].name, len(chosen))


def named(people: list[Person]) -> None:
    chosen = [p for p in people if p.age > 35]
    held = whole(chosen)
    groups = {"old": held}
    chosen = [p for p in people if p.age < 35]
    print(groups["old"][0].name, len(chosen))


def gathered(people: list[Person]) -> None:
    chosen = [p for p in people if p.age > 35]
    held = whole(chosen)
    groups = [held]
    again = [group for group in groups]
    chosen = [p for p in people if p.age < 35]
    print(again[0][0].name, len(chosen))


def items_only(people: list[Person]) -> None:
    chosen = [p for p in people if p.age > 35]
    oldest = [p for p in chosen if p.age > 45]
    chosen = [p for p in people if p.age < 35]
    print(oldest[0].name, len(chosen))


def main() -> None:
    people = [Person("ann", 30), Person("bob", 40), Person("cid", 50)]
    displayed(people)
    named(people)
    gathered(people)
    items_only(people)


if __name__ == "__main__":
    main()
