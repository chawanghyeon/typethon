from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    users[0].name = "z"
    print(matching)


if __name__ == "__main__":
    main()
