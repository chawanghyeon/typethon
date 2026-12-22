from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


@dataclass
class Group:
    users: list[User]


def members(groups: list[Group]) -> list[User]:
    out = [u for g in groups for u in g.users]
    return out


def main() -> None:
    print(members([Group([User("a", [])])]))


if __name__ == "__main__":
    main()
