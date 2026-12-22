from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def first(users: list[User]) -> list[User]:
    top = users[:1]
    return top


def main() -> None:
    print(first([User("a", [])]))


if __name__ == "__main__":
    main()
