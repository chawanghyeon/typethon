from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def main() -> None:
    users = [User("b", True), User("a", False), User("c", True)]
    matching = [u for u in users if u.active]
    matching.sort(key=lambda u: u.name)
    print(matching)
    matching.reverse()
    print(matching)
    ranked = sorted(users, key=lambda u: u.name)
    ranked.reverse()
    print([u.name for u in ranked])
    window = users[1:]
    window.reverse()
    print(window)
    users.append(User("d", True))
    print(len(users))


if __name__ == "__main__":
    main()
