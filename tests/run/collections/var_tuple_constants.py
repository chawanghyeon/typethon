NAMES: tuple[str, ...] = ("ann", "bob")
LIMITS = (1, 2, 3)


def pick(xs: tuple[int, ...] = (), scale: int = 1) -> int:
    return sum(xs) * scale


def describe(v: tuple[int, ...] | str) -> str:
    if isinstance(v, tuple):
        return f"{len(v)} items"
    return v


def main() -> None:
    print(NAMES, pick(), pick((1, 2), 3), describe((4, 5)), describe("s"))
    t: tuple[int, ...] = (1, 2)
    u = t
    t += (3,)
    print(t, u)
    pairs: tuple[tuple[int, str], ...] = ((1, "a"), (2, "b"))
    for n, s in pairs:
        print(n, s)
    print(set(t), list(LIMITS), tuple(NAMES), max(NAMES, key=len))


if __name__ == "__main__":
    main()
