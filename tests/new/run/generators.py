from collections.abc import Generator, Iterator

from typethon import inout, own


class Noisy:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("end of", self.name)


class Bag:
    def __init__(self) -> None:
        self.items: list[int] = [3, 4]

    def __iter__(self) -> Iterator[int]:
        return iter(self.items)

    def above(self, least: int) -> Iterator[int]:
        for item in self.items:
            if item > least:
                yield item


def upto(n: int) -> Iterator[int]:
    i = 0
    while i < n:
        yield i
        i += 1


def words(text: str) -> Iterator[str]:
    try:
        for word in text.split(" "):
            yield word + "!"
    finally:
        print("closed", text)


def walk(n: int) -> Iterator[int]:
    if n > 0:
        yield from walk(n - 1)
        yield n
        yield from walk(n - 1)


def counted(xs: list[str]) -> Generator[str, None, int]:
    total = 0
    for x in xs:
        yield x
        total += len(x)
    return total


def both(xs: list[str]) -> Iterator[str]:
    n = yield from counted(xs)
    yield f"n={n}"


def failing() -> Iterator[int]:
    yield 1
    raise ValueError("bad")


def leaky() -> Iterator[int]:
    it = upto(1)
    yield next(it)
    yield next(it)


def growing(xs: inout[list[str]]) -> Iterator[int]:
    for i in range(3):
        xs.append("x" * i)
        yield i


def keeps(noisy: own[Noisy]) -> Iterator[str]:
    yield noisy.name
    try:
        yield noisy.name + " again"
    except GeneratorExit:
        print("told to end")
        raise
    yield "last"


def made() -> Iterator[Noisy]:
    yield Noisy("one")
    yield Noisy("two")


def deep(n: int) -> Iterator[int]:
    yield from deep(n + 1)
    yield n


def first_of(text: str) -> str:
    try:
        for word in words(text):
            return word
    finally:
        print("left")
    return ""


def closed() -> None:
    for word in words("a bb ccc"):
        print(word)
        if word == "bb!":
            break
    print(first_of("p q"))
    kept = keeps(Noisy("kept"))
    print(next(kept), next(kept))
    del kept
    for one in made():
        print(one.name)
        break
    for n, one in zip([1], made()):
        print(n, one.name)
    never = words("never started")
    print("started", next(words("once")))


def raised() -> None:
    it = upto(1)
    print(next(it), next(it, None), next(it, -1))
    try:
        next(it)
    except StopIteration:
        print("no more")
    try:
        for x in failing():
            print(x)
    except ValueError as e:
        print("caught", e)
    try:
        for x in leaky():
            print(x)
    except RuntimeError as e:
        print("caught", e)
    count = 0
    try:
        for x in deep(0):
            count += 1
    except RecursionError:
        print("too deep", count)


def expressions() -> None:
    xs = ["x", "yy", "zzz"]
    marked = (x + "?" for x in xs if x != "yy")
    print(next(marked), list(marked))
    sizes = map(lambda s: len(s), xs)
    print(sum(sizes), list(map(str, [1, 2])), list(filter(lambda n: n > 1, [1, 2, 3])))
    for a, b in zip(upto(5), words("p q")):
        print(a, b)
    print(next((x for x in xs if len(x) > 1), "none"), next((x for x in xs if len(x) > 3), "none"))
    pairs = zip(xs, upto(9))
    print(next(pairs), list(pairs))


def main() -> None:
    print(sum(upto(1000)), list(upto(4)), list(walk(3)))
    print(list(both(["x", "yy"])))
    bag = Bag()
    print(list(bag), [x * 2 for x in bag.above(3)])
    names = ["a"]
    print(sum(growing(names)), names)
    closed()
    raised()
    expressions()


if __name__ == "__main__":
    main()
