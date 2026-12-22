from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("a", True), User("b", False)]
    found = [u for u in users if u.active]
    found = [User("c", True)]
    print(found)


if __name__ == "__main__":
    main()
