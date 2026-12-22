from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def active(users: list[User]) -> list[User]:
    matching = [u for u in users if u.active]
    return matching


def main() -> None:
    print(active([User("a", True)]))


if __name__ == "__main__":
    main()
