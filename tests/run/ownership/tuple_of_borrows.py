from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def pick(users: list[User]) -> str:
    out = ""
    for found in users:
        user, count = found, 1
        out += user.name + str(count + len(user.tags))
    return out


def with_field(users: list[User]) -> int:
    total = 0
    for u in users:
        tags, label = u.tags, u.name
        total += len(tags) + len(label)
    return total


def last_with_index(users: list[User]) -> str:
    best = users[0]
    place = 0
    for i, u in enumerate(users):
        if len(u.tags) > len(best.tags):
            best = u
            place = i
    return best.name + str(place)


def kept(users: list[User]) -> str:
    chosen = None
    for i, u in enumerate(users):
        if i == 1:
            chosen = u
    if chosen is None:
        return "none"
    return chosen.name


def main() -> None:
    users = [User("ann", ["a"]), User("bob", ["b", "c"]), User("cy", [])]
    print(pick(users))
    print(with_field(users))
    print(last_with_index(users))
    print(kept(users), kept([User("solo", [])]))


if __name__ == "__main__":
    main()
