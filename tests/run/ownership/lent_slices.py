from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def page(users: list[User], skip: int, limit: int) -> list[str]:
    window = users[skip : skip + limit]
    return [u.name + str(len(u.tags)) for u in window]


def first_ten(users: list[User]) -> int:
    top = users[:10]
    total = 0
    for u in top:
        total += len(u.tags)
    return total + len(top)


def from_table(table: dict[str, User], skip: int, limit: int) -> list[str]:
    rows = list(table.values())[skip : skip + limit]
    return [r.name for r in rows]


def tail(users: list[User]) -> int:
    rest = users[1:]
    return len(rest)


def newest(users: list[User]) -> list[str]:
    ranked = sorted(users, key=lambda u: len(u.tags))
    return [u.name for u in ranked]


def by_name(users: list[User]) -> dict[str, int]:
    index = {u.name: u for u in users}
    out: dict[str, int] = {}
    for key in index:
        out[key] = len(index[key].tags)
    return out


def main() -> None:
    users = [User("ann", ["a", "b"]), User("bob", []), User("cy", ["z"]), User("dee", ["q"])]
    print(page(users, 1, 2), page(users, 3, 10), page(users, 9, 2))
    print(first_ten(users))
    print(from_table({"a": User("s", ["w"]), "b": User("t", ["x"]), "c": User("u", [])}, 1, 5))
    print(tail(users), tail([]))
    print(newest(users))
    print(by_name(users))
    print(by_name([User("ann", ["dup", "dup"]), User("ann", ["one"])]))
    window = users[1:3]
    print(window)
    print(len(window))
    users.append(User("eve", []))
    print(len(users))


if __name__ == "__main__":
    main()
