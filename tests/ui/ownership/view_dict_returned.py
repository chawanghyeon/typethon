from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def index(users: list[User]) -> dict[str, User]:
    by_name = {u.name: u for u in users}
    return by_name


def main() -> None:
    print(index([User("a", [])]))


if __name__ == "__main__":
    main()
