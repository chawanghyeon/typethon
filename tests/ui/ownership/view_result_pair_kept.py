from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool



def split(users: list[User]) -> tuple[list[User], int]:
    return [u for u in users if u.active], len(users)


def main() -> None:
    users = [User("a", True), User("b", False)]
    pair = split(users)
    print(len(pair[0]))


if __name__ == "__main__":
    main()
