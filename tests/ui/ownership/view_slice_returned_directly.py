from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def rest(users: list[User]) -> list[User]:
    return users[1:]


def main() -> None:
    print(rest([User("a", []), User("b", [])]))


if __name__ == "__main__":
    main()
