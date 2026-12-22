from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


from collections.abc import Callable


def active(users: list[User]) -> list[User]:
    return [u for u in users if u.active]


def apply(f: Callable[[list[User]], list[User]], users: list[User]) -> int:
    return len(f(users))


def main() -> None:
    print(apply(active, [User("a", True)]))


if __name__ == "__main__":
    main()
