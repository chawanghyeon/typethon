from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    owner = User("a", [])
    user, count = owner, 1
    print(owner, user, count)


if __name__ == "__main__":
    main()
