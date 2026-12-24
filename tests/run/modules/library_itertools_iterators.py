import itertools
from collections.abc import Iterator
from itertools import islice, tee


def fibonacci() -> Iterator[int]:
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b


def told(limit: int) -> Iterator[int]:
    for n in range(limit):
        print("made", n)
        yield n


class Words:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def parts(self) -> Iterator[str]:
        yield from self.text.split()


def sliced() -> None:
    print(list(islice(fibonacci(), 8)), sum(islice(fibonacci(), 10)), list(islice(fibonacci(), 0)))
    print(list(itertools.islice(fibonacci(), 3, 9, 2)), tuple(islice(fibonacci(), 2, 4)))
    print([n * 2 for n in islice(itertools.count(5), 3)], sorted(islice(itertools.count(9, -3), 4)))
    print(" ".join(islice(Words("a b c d").parts(), 3)), max(islice(fibonacci(), 5, 7)))
    print(
        {n % 3 for n in islice(fibonacci(), 12) if n > 1},
        [f"{a}{n}" for a, n in islice(zip("abc", range(9), strict=False), 2)],
    )
    for word in islice(Words("one two three four").parts(), 1, None):
        if word == "three":
            continue
        print(word)
    print("no more words")


def resumed() -> None:
    steps = told(9)
    print(list(islice(steps, 2)))
    for n in islice(steps, 1, 4, 2):
        print("got", n)
    print(next(steps))
    print(next(islice(steps, 1, None), -1))
    print(next(islice(steps, 5, None), -1))


def views() -> None:
    ages = {"ann": 31, "bob": 27, "cid": 45}
    print(list(islice(ages.keys(), 2)), list(islice(ages.values(), 1, 3)), list(islice(ages.items(), 1)))
    print(list(islice(iter([4, 5, 6]), 2)), list(islice(range(10, 20), 0, 6, 3)), list(islice(reversed("xyz"), 2)))


def refused() -> None:
    for bound in (-1, 3):
        try:
            print(list(islice(fibonacci(), bound)))
        except ValueError as e:
            print(e)
    for start, step in [(-1, 1), (0, 0), (1, 2)]:
        try:
            print(list(islice(fibonacci(), start, 6, step)))
        except ValueError as e:
            print(e)


def shared() -> None:
    xs = [3, 1, 2]
    left, right = tee(xs)
    print(next(left))
    print(next(left))
    print(list(right), list(left))
    ahead, behind = itertools.tee("abcd")
    print(next(ahead))
    print([f"{a}{b}" for a, b in zip(behind, ahead, strict=False)])
    first, second, third = tee(sorted(xs), 3)
    print(list(first), list(islice(second, 2)), sum(third))


def main() -> None:
    sliced()
    resumed()
    views()
    refused()
    shared()


if __name__ == "__main__":
    main()
