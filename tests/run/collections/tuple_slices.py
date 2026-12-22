from typing import NamedTuple


class Pair(NamedTuple):
    name: str
    size: int
    tag: str


def tail(t: tuple[int, ...], a: int) -> tuple[int, ...]:
    return t[a:]


def main() -> None:
    v: tuple[int, ...] = (1, 2, 3, 4, 5)
    print(tail(v, 2), tail(v, -2), tail(v, 9), tail(v, -9), v[1:3], v[3:1], v[:], v[::2], v[::-1], v[-1:-4:-1])
    w: tuple[str, ...] = ("a", "bb", "ccc")
    print(w[1:], w[:-1], w[::-1])
    n = 1
    print(w[n : n + 1], v[: n + 2], len(v[n:]))
    t = (1, "x", 2.5, "yy")
    print(t[1:], t[:2], t[-2:], t[1:3], t[::2], t[::-1], t[3:0:-2], t[:])
    print(t[-9:2], t[1:9], t[9:0:-1])
    s = t[1:]
    print(s, t, s[0] + "!")
    q = ("p" + "q", "r" * 2, 3)
    a, b = q[:2]
    print(a, b, q[1:][0], q[::-1][0])
    p = Pair("n", 4, "z")
    print(p[1:], p[:1], p[::-1], p)
    nested = ((1, 2), (3, 4), (5, 6))
    print(nested[1:], nested[:-1][0][1])
    for x in v[1:3]:
        print(x)
    print(sum(v[1:]), v[1:] == (2, 3, 4, 5), v[1:] + v[:1])


if __name__ == "__main__":
    main()
