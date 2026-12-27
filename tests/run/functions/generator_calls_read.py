import copy
from collections.abc import Iterator
from typing import TypeVar

from typethon import own

T = TypeVar("T")


class Shelf:
    def __init__(self, books: own[list[str]]) -> None:
        self.books: list[str] = books

    def titles(self) -> Iterator[str]:
        for book in self.books:
            yield book.title()

    def sizes(self) -> Iterator[int]:
        for book in self.books:
            yield len(book)


class Plain:
    def titles(self) -> list[str]:
        return ["plain"]


def each(items: list[T]) -> Iterator[T]:
    for x in items:
        yield copy.deepcopy(x)


def indent(text: str, prefix: str) -> str:
    def lines() -> Iterator[str]:
        for line in text.splitlines(True):
            yield prefix + line

    return "".join(lines())


def main() -> None:
    print(indent("a\nb", "> "))
    shelf = Shelf(["dune", "emma", "it"])
    print("/".join(shelf.titles()), "/".join(Plain().titles()))
    print(sum(shelf.sizes()), max(shelf.sizes()), min(shelf.sizes()), sorted(shelf.sizes()))
    limit = 3

    def counts() -> Iterator[int]:
        for n in range(limit):
            print("make", n)
            yield n

    print(list(counts()), tuple(counts()))
    print(set(counts()) == {0, 1, 2}, len(frozenset(counts())))
    print(sum(counts()), max(counts()), min(counts()))
    print(any(n == 1 for n in counts()), any(n > 5 for n in counts()))
    print(sorted(counts(), key=lambda n: -n), max(counts(), key=lambda n: -n))
    found = [9]
    found.extend(counts())
    found.extend(each([7, 8]))
    print(found, sum(each([1, 2])), "".join(each(["a", "b"])))

    def flags() -> Iterator[bool]:
        print("first")
        yield True
        print("second")
        yield False

    print(any(flags()), all(flags()))
    nothing = Shelf([])
    print(max(nothing.sizes(), default=-1), "".join(nothing.titles()) == "")


if __name__ == "__main__":
    main()
