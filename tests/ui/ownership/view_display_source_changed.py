from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", []), User("b", [])]
    both = [users[0], users[1]]
    users.append(User("c", []))
    print(both)


if __name__ == "__main__":
    main()
