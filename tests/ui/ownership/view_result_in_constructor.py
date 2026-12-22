from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool



@dataclass
class Page:
    items: list[User]
    total: int


def active(users: list[User]) -> list[User]:
    return [u for u in users if u.active]


def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = active(users)
    page = Page(matching, len(matching))
    print(page.total)


if __name__ == "__main__":
    main()
