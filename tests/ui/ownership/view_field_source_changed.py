from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", ["x"]), User("b", [])]
    tags = [u.tags for u in users]
    users.append(User("c", []))
    print(tags)


if __name__ == "__main__":
    main()
