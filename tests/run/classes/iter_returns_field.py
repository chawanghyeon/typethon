from collections.abc import Iterator

from typethon import own


class T:
    def __init__(self, rows: own[list[int]]) -> None:
        self.rows: list[int] = rows

    def __iter__(self) -> Iterator[int]:
        yield from self.rows

    def names(self) -> Iterator[str]:
        for r in self.rows:
            yield str(r)


def main() -> None:
    t = T([1, 2])
    print(list(t), list(t.names()))


if __name__ == "__main__":
    main()
