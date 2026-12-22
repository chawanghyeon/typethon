from dataclasses import dataclass

from typethon import own


@dataclass
class User:
    name: str
    active: bool



def active(users: list[User]) -> list[User]:
    return [u for u in users if u.active]


def total(users: own[list[User]]) -> int:
    return len(users)


def main() -> None:
    users = [User("a", True), User("b", False)]
    print(total(active(users)))


if __name__ == "__main__":
    main()
