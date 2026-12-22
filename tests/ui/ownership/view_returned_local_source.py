from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def active() -> list[User]:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    return matching


def main() -> None:
    print(active())


if __name__ == "__main__":
    main()
