
from typethon import own

class P:
    def __init__(self, n: int) -> None:
        self.n: int = n
    def __repr__(self) -> str:
        return f"P({self.n})"

class Node:
    def __init__(self, v: int, nxt: "own[Node | None]" = None) -> None:
        self.v: int = v
        self.nxt: "Node | None" = nxt

def rest() -> list[int]:
    print("rest")
    return [1, 2]

def main() -> None:
    xs = [1, 2, 3, 4, 5]
    xs[1:3] = [9]
    xs[:0] = rest()
    del xs[-2:]
    print(xs, *xs, sep="-")
    e: list[int] = []
    print(*e, "a", *e, "b", *xs)
    print(*e)
    print(*e, *e, *xs, *(str(x) for x in xs), end="!\n")
    ps = [P(1)]
    ps.extend([P(2), P(3)])
    ps += [P(4)]
    ps[1:3] = [P(7)]
    print(ps)
    d = {"a": P(1)}
    d.update({"b": P(2), "a": P(3)})
    d |= {"c": P(4)}
    print(d)
    t: tuple[int, ...] = (*xs, 5)
    pair = (1, "x")
    print(t, (*pair, 2.5, *pair), len((*xs, 0)))
    print(len(range(3, 20, 4)), len(range(5)))
    for col in zip(*[[1, 2], [3, 4], [5, 6]]):
        print(col)
    try:
        print(list(zip(*[[1, 2], [3]], strict=True)))
    except ValueError as err:
        print(err)
    print(Node(1, Node(2)).v)
    print(*map(str.upper, ["a", "b"]), sep="/")
    del xs[::2]
    print(xs)

if __name__ == "__main__":
    main()
