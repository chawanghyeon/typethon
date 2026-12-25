from dataclasses import dataclass


@dataclass
class User:
    name: str
    age: int


def show(n: int) -> int:
    print("make", n)
    return n * 2


def older(users: list[User], limit: int) -> str:
    for name in (u.name for u in users if u.age > limit):
        return name
    return "nobody"


def main() -> None:
    n = 7
    for x in (show(n) for n in range(5) if n % 2):
        if x == 2:
            continue
        print("got", x, n)
        break
    else:
        print("never")
    for k, v in ((v, k) for k, v in {"a": 1, "b": 2}.items()):
        print(k, v)
    print("end")
    for pair in ((a, b) for a in range(3) for b in "xy" if a != 1):
        if pair == (2, "x"):
            break
        print(pair)
    print([y + 1 for y in (x * x for x in range(4) if x) if y > 1])
    print({w: len(w) for w in (t.strip() for t in " a, bb ,c".split(","))})
    users = [User("ann", 30), User("bob", 50)]
    print(older(users, 40), older(users, 60))


if __name__ == "__main__":
    main()
