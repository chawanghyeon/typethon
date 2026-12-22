from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool



def active(users: list[User]) -> list[User]:
    return [u for u in users if u.active]


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = active(users)
    matching.append(User("c", True))
    print(len(matching))


if __name__ == "__main__":
    main()
