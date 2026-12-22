from typethon import inout


def find(d: dict[str, int], k: str) -> int:
    if (m := d.get(k)) is not None:
        return m + 1
    return -1


def words(text: str) -> list[str]:
    out: list[str] = []
    for w in text.split():
        if (n := len(w)) > 2:
            out.append(f"{w}:{n}")
    return out


def drain(items: inout[list[str]]) -> int:
    total = 0
    while (n := len(items)) > 0:
        total += n
        items.pop()
    return total


def chain(x: int) -> str:
    if (a := x * 2) > 10:
        return f"big {a}"
    elif (b := a + 1) > 5:
        return f"mid {b}"
    return "small"


def squares(xs: list[int]) -> list[int]:
    return [y for x in xs if (y := x * x) > 4]


def last(xs: list[int]) -> int:
    z = 0
    ys = [(z := x + 1) for x in xs]
    return z + len(ys)


def both(a: int, b: int) -> int:
    if (p := a + 1) > 0 and (q := b + 1) > 0:  # noqa: F841
        return p + 1
    return 0


def either(a: int, b: int) -> int:
    if (p := a) > 5 or (q := b) > 5:  # noqa: F841
        return 1
    return 2


def args(a: int) -> int:
    return max(t := a + 1, 3) + t


def text(s: str) -> str:
    if (up := s.upper()) != s:
        return up + s
    return s


def owned(n: int) -> int:
    if (xs := [n, n + 1]) and len(xs) > 1:
        return xs[1]
    return 0


def main() -> None:
    print(find({"a": 1}, "a"), find({"a": 1}, "b"))
    print(words("a bcd efgh ij"))
    pending = ["a", "b", "c"]
    print(drain(pending), pending)
    print(chain(7), chain(3), chain(1))
    print(squares([1, 2, 3, 4]))
    print(last([1, 2, 3]))
    print(both(1, 2), both(-5, 2), both(1, -9))
    print(either(9, 0), either(0, 9), either(0, 0))
    print(args(5), args(1))
    print(text("abc"), text("ABC"))
    print(owned(4))


if __name__ == "__main__":
    main()
