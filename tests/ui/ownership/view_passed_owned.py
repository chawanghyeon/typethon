from typethon import own
from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def take(xs: own[list[User]]) -> None:
    print(len(xs))


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    take(matching)


if __name__ == "__main__":
    main()
