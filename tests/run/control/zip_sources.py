from collections.abc import Iterator


def words(n: int) -> Iterator[str]:
    for i in range(n):
        yield "w" + str(i)


def numbers(n: int) -> Iterator[int]:
    for i in range(n):
        yield i * 10


def sequences(t: tuple[int, ...], xs: list[int]) -> None:
    for a, b in zip(t, xs, strict=False):
        print(a, b)
    for i, a in enumerate(t, 1):
        print(i, a)
    for a in reversed(t):
        print(a)
    for a, c in zip(xs, "héllo", strict=False):
        print(a, c)
    for i, c in enumerate("añb"):
        print(i, c)
    for a, r in zip(xs, range(10, 0, -3), strict=False):
        print(a, r)
    for i, r in enumerate(range(2, 8, 2), 5):
        print(i, r)


def hashed(xs: list[int], s: set[int], d: dict[str, int]) -> None:
    for a, e in zip(xs, s, strict=False):
        print(a, e)
    for i, e in enumerate(s):
        print(i, e)
    for k, v in zip(d.keys(), d.values(), strict=False):
        print(k, v)
    for k, x in zip(d, xs, strict=False):
        print(k, x)
    for i, v in enumerate(d.values()):
        print(i, v)
    for i, k in enumerate(d):
        print(i, k)


def gaps() -> None:
    s = {4, 5, 6, 7}
    d = {"a": 1, "b": 2, "c": 3}
    s.discard(5)
    d.pop("a")
    for k, e in zip(d, s, strict=False):
        print(k, e)
    for i, e in enumerate(s):
        print(i, e)


def iterators(xs: list[int], names: list[str]) -> None:
    for a, g in zip(xs, numbers(2), strict=False):
        print(a, g)
    for name, w in zip(names, words(5), strict=False):
        print(name, w)
    for i, w in enumerate(words(3)):
        print(i, w)
    for w, n in zip(words(2), numbers(5), strict=False):
        print(w, n)
    it = numbers(6)
    for a, g in zip(xs, it, strict=False):
        print(a, g)
    print(next(it))
    print([a + b for a, b in zip(xs, numbers(10), strict=False)])
    print(list(zip(xs, "ab", strict=False)))
    print(dict(zip(names, range(5), strict=False)))
    print(sum(a * b for a, b in zip(xs, range(1, 9), strict=False)))


def backwards() -> None:
    for c in reversed("héllo wörld"):
        print(c)
    print([c for c in reversed("añb")])
    for c in reversed(""):
        print(c)


def main() -> None:
    xs = [4, 5, 6]
    names = ["ann", "bob", "cy", "dee"]
    sequences((1, 2, 3, 4), xs)
    hashed(xs, {4, 5, 6, 7}, {"a": 1, "b": 2, "c": 3})
    iterators(xs, names)
    gaps()
    backwards()


if __name__ == "__main__":
    main()
