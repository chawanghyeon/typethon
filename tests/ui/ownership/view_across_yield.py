from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def names(users: list[User]) -> Iterator[int]:
    matching = [u for u in users if u.active]
    yield 1
    yield len(matching)


def main() -> None:
    for n in names([User("a", True)]):
        print(n)


if __name__ == "__main__":
    main()
