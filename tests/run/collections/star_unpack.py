def split(line: str) -> tuple[str, list[str]]:
    key, *values = line.split(",")
    return key, values


def ends(xs: list[int]) -> tuple[int, list[int], int]:
    first, *middle, last = xs
    return first, middle, last


def lines(text: str) -> tuple[list[str], str]:
    *init, last = text.split("\n")
    return init, last


def swallow(xs: list[str]) -> str:
    try:
        head, *tail = xs
        return head + str(len(tail))
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    print(split("a,b,c"), split("only"))
    print(ends([1, 2, 3, 4]), ends([1, 2]), lines("x\ny\nz"), lines("solo"))
    first, *others = "abc"
    print(first, others)
    *pre, last = [1, 2, 3, 4]
    print(pre, last)
    a, b, *c, d = [1, 2, 3, 4, 5, 6]
    print(a, b, c, d)
    p, *q, r = [10, 20]
    print(p, q, r)
    s = "abc"
    s, *tail = s
    print(s, tail)
    t: tuple[int, ...] = (5, 6, 7)
    h, *rest = t
    print(h, rest)
    (*only,) = [4, 5]
    print(only)
    print(swallow([]), swallow(["a", "b"]))
    try:
        print(ends([1]))
    except ValueError as e:
        print(f"ValueError: {e}")
    try:
        print(ends([]))
    except ValueError as e:
        print(f"ValueError: {e}")


if __name__ == "__main__":
    main()
