from dataclasses import dataclass


@dataclass
class Address:
    city: str
    lines: list[str]


@dataclass
class User:
    name: str
    address: Address
    friends: list[str]


@dataclass
class Group:
    title: str
    users: list[User]


def cities(users: list[User]) -> int:
    places = [u.address for u in users]
    total = 0
    for p in places:
        total += len(p.lines)
    return total + len(places)


def known(db: dict[str, User], keys: list[str]) -> list[str]:
    found = [db[k] for k in keys if k in db]
    return [f.name for f in found]


def nested(groups: list[Group]) -> int:
    members = [u for g in groups for u in g.users]
    return len(members) + sum(len(m.friends) for m in members)


def either(users: list[User], flag: bool) -> int:
    chosen = [u.address if flag else users[0].address for u in users]
    return len(chosen)


def backwards(users: list[User]) -> list[str]:
    rows = list(reversed(users))
    return [r.name for r in rows]


def filtered(users: list[User]) -> int:
    rows = list(filter(lambda u: len(u.friends) > 0, users))
    return len(rows)


def pair(users: list[User]) -> list[str]:
    out: list[str] = []
    for u in users:
        both = [u, u]
        out.append(str(len(both)) + both[0].name)
    return out


def main() -> None:
    ann = User("ann", Address("seoul", ["a", "b"]), ["bob"])
    bob = User("bob", Address("busan", ["c"]), [])
    users = [ann, bob]
    print(cities(users))
    print(
        known(
            {"ann": User("ann", Address("x", []), []), "bob": User("bob", Address("y", ["q"]), ["z"])},
            ["bob", "zed", "ann"],
        )
    )
    groups = [Group("g1", [User("u1", Address("c1", []), ["f"])]), Group("g2", [User("u2", Address("c2", []), [])])]
    print(nested(groups))
    print(either(users, True), either(users, False))
    print(backwards(users))
    print(filtered(users))
    print(pair(users))
    places = [u.address for u in users]
    print(places)
    users.append(User("cy", Address("daegu", []), []))
    print(len(users))


if __name__ == "__main__":
    main()
