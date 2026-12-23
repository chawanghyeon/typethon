from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool



def split(users: list[User]) -> tuple[list[User], int]:
    return [u for u in users if u.active], len(users)


class Holder:
    def __init__(self) -> None:
        self.items: list[User] = []
        self.count: int = 0

    def fill(self, users: list[User]) -> None:
        self.items, self.count = split(users)


def main() -> None:
    holder = Holder()
    holder.fill([User("a", True)])
    print(holder.count)


if __name__ == "__main__":
    main()
