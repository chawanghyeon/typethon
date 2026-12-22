from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    users = [User("a", []), User("b", ["x"])]
    ranked = sorted(users, key=lambda u: len(u.tags))
    ranked.append(User("c", []))
    print(ranked)


if __name__ == "__main__":
    main()
