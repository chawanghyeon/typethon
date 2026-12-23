import copy
from dataclasses import dataclass


@dataclass
class User:
    name: str
    age: int
    tags: list[str]


@dataclass
class Group:
    users: list[User]


def adults(users: list[User]) -> list[User]:
    return copy.deepcopy([u for u in users if u.age >= 18])


def window(users: list[User], skip: int, limit: int) -> list[User]:
    return copy.deepcopy(users[skip : skip + limit])


def rest(users: list[User]) -> list[User]:
    return copy.deepcopy(users[1:])


def ranked(users: list[User]) -> list[User]:
    return copy.deepcopy(sorted(users, key=lambda u: len(u.tags)))


def kept(users: list[User]) -> list[User]:
    found = [u for u in users if u.age > 0]
    found.sort(key=lambda u: u.age)
    return copy.deepcopy(found)


def backwards(users: list[User]) -> list[User]:
    found = [u for u in users]
    found.reverse()
    return copy.deepcopy(found)


def members(groups: list[Group]) -> list[User]:
    out = [u for g in groups for u in g.users]
    return copy.deepcopy(out)


def by_name(users: list[User]) -> dict[str, User]:
    return copy.deepcopy({u.name: u for u in users})


def pick(users: list[User], adult: bool) -> list[User]:
    if adult:
        return adults(users)
    return []


def choose(users: list[User], adult: bool) -> list[User]:
    return adults(users) if adult else window(users, 0, 1)


def names(users: list[User]) -> list[str]:
    return [u.name for u in kept(users)]


def main() -> None:
    users = [User("ann", 30, ["a"]), User("bob", 12, []), User("cy", 45, ["z", "y"])]
    old = adults(users)
    print(len(old), old[0].name, old[1].name)
    for u in window(users, 1, 5):
        print(u.name)
    print(len(rest(users)), len(rest([])))
    print([u.name for u in ranked(users)])
    print(names(users))
    print([u.name for u in backwards(users)])
    groups = [Group([User("g", 20, [])]), Group([User("h", 1, [])]), Group([])]
    print(len(members(groups)))
    index = by_name(users)
    for key in index:
        print(key, index[key].age)
    print(len(pick(users, True)), len(pick(users, False)))
    print(len(choose(users, True)), len(choose(users, False)))
    top = kept(users)
    print(top[0].name, top[-1].name)
    users.append(User("dee", 5, []))
    print(len(users))


if __name__ == "__main__":
    main()
