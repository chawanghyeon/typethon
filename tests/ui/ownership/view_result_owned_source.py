from dataclasses import dataclass

from typethon import own


@dataclass
class User:
    name: str
    active: bool



def active(users: own[list[User]]) -> list[User]:
    return [u for u in users if u.active]


def main() -> None:
    print(len(active([User("a", True), User("b", False)])))


if __name__ == "__main__":
    main()
