from collections.abc import Iterator
from dataclasses import dataclass

from typethon import inout


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def evens(xs: list[int]) -> Iterator[int]:
    for x in xs:
        if x % 2 == 0:
            yield x


def words(text: str) -> Iterator[str]:
    for word in text.split():
        yield word.upper()


def numbered(names: list[str]) -> Iterator[tuple[int, str]]:
    i = 0
    for name in names:
        i += 1
        yield i, name


def doubled(xs: list[int]) -> Iterator[int]:
    for x in evens(xs):
        yield x * 2
    yield from countdown(2)


def first_word(text: str) -> Iterator[str]:
    parts = text.split()
    if not parts:
        return
    yield parts[0]
    yield "never"


def drained(xs: inout[list[int]]) -> Iterator[int]:
    while xs:
        yield xs.pop()


def tagged(tag: str, n: int) -> Iterator[str]:
    for i in range(n):
        yield f"{tag}{i}"


@dataclass
class Shelf:
    books: list[str]

    def titled(self, prefix: str) -> Iterator[str]:
        for b in self.books:
            if b.startswith(prefix):
                yield b


def main() -> None:
    for x in countdown(3):
        print(x)
    xs = [1, 2, 3, 4, 5, 6]
    print([x for x in evens(xs)])
    print(list(words("to be or not")))
    for i, name in numbered(["ann", "bob"]):
        print(i, name)
    print([d for d in doubled(xs) if d > 1])
    print(list(first_word("")), list(first_word("one two")))
    shelf = Shelf(["dune", "emma", "dracula"])
    print(list(shelf.titled("d")))
    it = countdown(2)
    print(next(it), next(it, -1), next(it, -1))
    total = 0
    for x in countdown(100):
        if x < 95:
            break
        total += x
    print(total)
    found = ""
    for w in words("alpha beta gamma"):
        if w.startswith("B"):
            found = w
            break
    print(found)
    print(sum(x for x in countdown(4)), max(w for w in words("b a c")))
    print(sum(countdown(4)), sorted(words("b a c")), set(evens(xs)), len(list(shelf.titled("e"))), min(countdown(3)))
    stack = [1, 2, 3]
    for x in drained(stack):
        print(x)
    print(stack)
    rest = countdown(5)
    for x in rest:
        if x == 3:
            break
    print(next(rest, 0), list(rest), next(rest, 0))
    labels = tagged("t", 3)
    print(next(labels), next(labels, None), next(labels, None), next(labels, None))


if __name__ == "__main__":
    main()
