from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def ranked(users: list[User]) -> list[User]:
    return sorted(users, key=lambda u: len(u.tags))


def main() -> None:
    print(ranked([User("a", [])]))


if __name__ == "__main__":
    main()
