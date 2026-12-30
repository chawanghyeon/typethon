from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool



def pick(users: list[User], active: bool) -> list[User]:
    if active:
        return [u for u in users if u.active]
    return [User("none", False)]


def main() -> None:
    print(len(pick([User("a", True)], True)))


if __name__ == "__main__":
    main()
