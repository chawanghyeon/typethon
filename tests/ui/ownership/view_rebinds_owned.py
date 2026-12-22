from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("a", True), User("b", False)]
    found = [User("c", True)]
    found = [u for u in users if u.active]
    print(found)


if __name__ == "__main__":
    main()
