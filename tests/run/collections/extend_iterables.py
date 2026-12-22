from dataclasses import dataclass


@dataclass
class P:
    n: int


def evens(limit: int) -> list[int]:
    out: list[int] = []
    out.extend(i for i in range(limit) if i % 2 == 0)
    return out


def main() -> None:
    xs = [1]
    xs.extend(range(2, 5))
    xs.extend(x * 10 for x in [1, 2])
    pair: tuple[int, ...] = (12, 13)
    xs.extend(pair)
    xs += pair
    chosen = {7}
    xs.extend(chosen)
    d = {20: "a", 21: "b"}
    xs.extend(d)
    xs.extend(d.keys())
    xs.extend(reversed([30, 31]))
    print(xs, evens(7))
    words = ["a"]
    letters = "bc"
    words.extend(letters)
    words.extend(w.upper() for w in ["x", "y"])
    names = {"q": 1, "r": 2}
    words.extend(names)
    trail: tuple[str, ...] = ("t", "u")
    words += trail
    print(words)
    ps = [P(1)]
    ps.extend(P(i) for i in range(2, 4))
    ps[1].n = 50
    print(ps)
    nested = [[1]]
    nested.extend([i] for i in range(3))
    print(nested)
    print([1, 2, 3, 2, 1].index(2, 2), [1, 2, 3, 2, 1].index(2, 0, 2), [1, 2, 3].index(3, -1), [1, 2, 3].index(1, -9))
    print(["x", "y", "x"].index("x", 1), ["x", "y"].index("y", 0, 99))
    try:
        print([1, 2, 3].index(1, 1))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(["a", "b"].index("b", 0, 1))
    except ValueError as e:
        print("ValueError:", e)


if __name__ == "__main__":
    main()
