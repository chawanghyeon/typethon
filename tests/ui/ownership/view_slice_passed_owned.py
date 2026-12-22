from typethon import own
from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def take(xs: own[list[User]]) -> None:
    print(len(xs))


def main() -> None:
    users = [User("a", []), User("b", [])]
    take(users[:1])


if __name__ == "__main__":
    main()
