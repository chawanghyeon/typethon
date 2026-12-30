import copy
from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool
    tags: list[str]


def names(users: list[User]) -> list[str]:
    return [u.name for u in users]


def first_name(users: list[User]) -> str:
    matching: list[User] = [u for u in users if u.active]
    if not matching:
        return "none"
    return matching[0].name + str(len(matching[0].tags))


def main() -> None:
    users = [User("ann", True, ["x", "y"]), User("bob", False, []), User("cy", True, ["z"])]
    active = [u for u in users if u.active]
    print(names(active), len(active), active[0].name, active)
    for u in active:
        print(u.name)
    print(first_name(users))
    pairs = [(i, u) for i, u in enumerate(users)]
    print(pairs[1][1].tags, pairs)
    for u in sorted(users, key=lambda u: u.name, reverse=True):
        print(u.name)
    front = users[0] if users else None
    if front is not None:
        print(front.name)
    table = {"a": User("t", True, ["q"]), "b": User("u", False, [])}
    values = list(table.values())
    print(names(values))
    got = table.get("a")
    if got is not None:
        print(got.name, got)
    print(table.get("zz"), table.get("b", User("d", True, [])))
    for u in users[1:] + users[:1]:
        print(u)
    print([*users[1:], User("new", False, []), users[0]])
    for k, v in sorted(copy.deepcopy(table).items(), key=lambda p: p[1].name):
        print(k, v)
    users.append(User("dee", True, []))
    print(len(users))


if __name__ == "__main__":
    main()
