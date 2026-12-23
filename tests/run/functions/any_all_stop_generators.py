from collections.abc import Iterator

from typethon import own


class Source:
    def __init__(self, items: own[list[bool]]) -> None:
        self.items: list[bool] = items

    def flags(self) -> Iterator[bool]:
        for k, item in enumerate(self.items):
            print("item", k)
            yield item


def flags() -> Iterator[bool]:
    print("first")
    yield True
    print("second")
    yield False


def endless(first: bool) -> Iterator[bool]:
    while True:
        yield first
        first = not first


def failing() -> Iterator[bool]:
    yield False
    raise ValueError("read too far")


def main() -> None:
    print(any(flags()), all(flags()))
    print(any(endless(False)), all(endless(True)))
    print(all(failing()))
    try:
        print(any(failing()))
    except ValueError as e:
        print(e)
    source = Source([True, False, True])
    print(any(source.flags()), all(source.flags()))
    if not all(source.flags()):
        print("not all")


if __name__ == "__main__":
    main()
