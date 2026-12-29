from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def names(users: list[User]) -> list[str]:
    return [u.name for u in users]


def oldest(users: list[User]) -> User | None:
    return User(users[0].name, []) if users else None


def cut(at: int) -> int:
    print("cut", at)
    return at


def main() -> None:
    users = [User("a", ["x"]), User("b", []), User("c", ["y", "z"])]
    for i in range(len(users)):
        print(names(users[:i] + users[i + 1 :]), oldest(users[:i] + users[i + 1 :]))
    for u in users[1:] + users[:1]:
        print(u.name, u.tags)
    print(names([*users[-1:], users[0], *users]), len(users[:1] + users))
    print(names(users[cut(1) :] + users[: cut(2)]))
    grid = [[1], [2, 3], [4]]
    for row in grid[2:] + grid[:2]:
        print(row)
    print(sum(len(r) for r in grid[1:] + grid[1:]), len(grid[:1] + grid[1:]))
    text = {"k": grid}
    for row in text["k"][:1] + text["k"][2:]:
        print(row)


if __name__ == "__main__":
    main()
