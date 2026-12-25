from typethon import inout


def show(xs: list[int], n: int) -> int:
    return len(xs) + n


def grow(xs: inout[list[int]], n: int) -> int:
    xs.append(n)
    return len(xs)


def clear(xs: inout[list[int]], n: int) -> int:
    xs.clear()
    return n


def main() -> None:
    table = {"show": show, "grow": grow, "clear": clear}
    xs = [1]
    for name in ("grow", "show", "clear", "show"):
        print(name, table[name](xs, 7), xs)
    steps = [grow, show]
    print([step(xs, 3) for step in steps], xs)


if __name__ == "__main__":
    main()
