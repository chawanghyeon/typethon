from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    other = matching
    users.clear()
    print(other)


if __name__ == "__main__":
    main()
