from dataclasses import dataclass

from typethon import inout


@dataclass
class User:
    name: str
    active: bool
    tags: list[str]


def names(users: list[User]) -> list[str]:
    return [u.name for u in users]


def count_tags(users: list[User]) -> int:
    total = 0
    for u in users:
        total += len(u.tags)
    return total


def active_names(users: list[User]) -> list[str]:
    matching = [u for u in users if u.active]
    return names(matching)


def table_values(table: dict[str, User]) -> int:
    values = list(table.values())
    return len(values) + count_tags(values)


def chained(users: list[User]) -> int:
    active = [u for u in users if u.active]
    tagged = [u for u in active if u.tags]
    return len(active) * 10 + len(tagged)


def after_use(users: inout[list[User]]) -> list[str]:
    seen = [u for u in users if u.active]
    first = len(seen)
    users.append(User("new", True, []))
    return [str(first), str(len(users))]


def per_round(users: list[User]) -> list[int]:
    sizes: list[int] = []
    for limit in range(3):
        small = [u for u in users if len(u.tags) <= limit]
        sizes.append(len(small))
    return sizes


def pick(users: list[User], flag: bool) -> int:
    if flag:
        chosen = [u for u in users if u.active]
    else:
        chosen = [u for u in users if not u.active]
    return len(chosen)


def long_rows(grid: list[list[int]]) -> int:
    rows = [r for r in grid if len(r) > 1]
    total = 0
    for r in rows:
        total += sum(r)
    return total + len(rows)


def first_name(users: list[User]) -> str:
    matching: list[User] = [u for u in users if u.active]
    if not matching:
        return "none"
    return matching[0].name + str(len(matching[0].tags))


def main() -> None:
    users = [User("ann", True, ["x", "y"]), User("bob", False, []), User("cy", True, ["z"])]
    print(active_names(users))
    print(table_values({"a": User("t", True, ["q"]), "b": User("u", False, [])}))
    print(chained(users))
    print(after_use(users))
    print(len(users), per_round(users))
    print(pick(users, True), pick(users, False))
    print(long_rows([[1], [2, 3], [4, 5, 6]]))
    print(first_name(users), first_name([]))
    matching = [u for u in users if u.active]
    print(matching)
    print([m.name for m in matching])
    users.append(User("dee", True, []))
    print(len(users))


if __name__ == "__main__":
    main()
