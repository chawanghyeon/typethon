from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", []), User("b", [])]
    top = users[:1]
    users.clear()
    print(len(top))


if __name__ == "__main__":
    main()
