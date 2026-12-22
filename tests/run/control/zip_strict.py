from collections.abc import Iterator


def numbers(n: int) -> Iterator[int]:
    for i in range(n):
        yield i * 2


def pairs(xs: list[int], ys: list[str]) -> None:
    try:
        for a, b in zip(xs, ys, strict=True):
            print(a, b)
    except ValueError as e:
        print("error", e)


def triples(xs: list[int], ys: list[int], zs: list[int]) -> None:
    try:
        for a, b, c in zip(xs, ys, zs, strict=True):
            print(a, b, c)
    except ValueError as e:
        print("error", e)


def sources(xs: list[int], text: str) -> None:
    try:
        for a, c in zip(xs, text, strict=True):
            print(a, c)
    except ValueError as e:
        print("error", e)
    try:
        for a, g in zip(xs, numbers(2), strict=True):
            print(a, g)
    except ValueError as e:
        print("error", e)
    try:
        for g, a in zip(numbers(5), xs, strict=True):
            print(g, a)
    except ValueError as e:
        print("error", e)
    try:
        print([a + b for a, b in zip(xs, range(5), strict=True)])
    except ValueError as e:
        print("error", e)


def stops(xs: list[int], ys: list[int]) -> None:
    for a, b in zip(xs, ys, strict=True):
        if a > 1:
            break
        print(a, b)
    else:
        print("never")
    for a, b in zip(xs, ys, strict=True):
        print(a, b)
    print("done")


def main() -> None:
    pairs([1, 2, 3], ["a", "b", "c"])
    pairs([1, 2, 3], ["a", "b"])
    pairs([1, 2], ["a", "b", "c"])
    pairs([], [])
    triples([1, 2], [3, 4], [5, 6])
    triples([1, 2], [3, 4, 5], [6, 7])
    triples([1, 2], [3, 4], [5])
    triples([1, 2, 3], [4, 5], [6])
    triples([1], [2, 3], [4, 5])
    sources([0, 1, 2], "abc")
    sources([0, 1, 2], "ab")
    sources([0, 1], "abc")
    stops([1, 2], [3, 4])


if __name__ == "__main__":
    main()
