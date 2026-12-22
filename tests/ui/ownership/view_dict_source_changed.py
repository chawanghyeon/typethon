from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", []), User("b", [])]
    by_name = {u.name: u for u in users}
    users.append(User("c", []))
    print(len(by_name))


if __name__ == "__main__":
    main()
