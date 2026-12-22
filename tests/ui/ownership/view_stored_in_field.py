from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


@dataclass
class Team:
    members: list[User]


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = [u for u in users if u.active]
    team = Team(matching)
    print(team)


if __name__ == "__main__":
    main()
