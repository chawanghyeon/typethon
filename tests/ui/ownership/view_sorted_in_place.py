from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    matching.sort(key=lambda u: u.name)
    print(matching)


if __name__ == "__main__":
    main()
