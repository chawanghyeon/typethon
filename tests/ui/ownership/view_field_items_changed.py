from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", ["x"]), User("b", [])]
    tags = [u.tags for u in users]
    for t in tags:
        t.append("z")
    print(users)


if __name__ == "__main__":
    main()
