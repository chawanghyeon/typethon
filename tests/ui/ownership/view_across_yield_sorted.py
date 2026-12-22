from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def names(users: list[User]) -> Iterator[int]:
    ranked = sorted(users, key=lambda u: len(u.tags))
    yield 1
    yield len(ranked)


def main() -> None:
    for n in names([User("a", [])]):
        print(n)


if __name__ == "__main__":
    main()
