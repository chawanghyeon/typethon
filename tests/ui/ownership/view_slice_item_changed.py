from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", []), User("b", [])]
    top = users[:1]
    for t in top:
        t.name = "z"
    print(users)


if __name__ == "__main__":
    main()
