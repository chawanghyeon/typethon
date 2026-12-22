from typethon import own
from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def take(table: own[dict[str, User]]) -> None:
    print(len(table))


def main() -> None:
    users = [User("a", [])]
    take({u.name: u for u in users})


if __name__ == "__main__":
    main()
