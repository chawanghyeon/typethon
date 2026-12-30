from collections.abc import Iterator
from typing import Protocol


class Source(Protocol):
    def each(self) -> Iterator[str]: ...


class Words:
    def each(self) -> Iterator[str]:
        yield "word"


class Numbers:
    def each(self) -> Iterator[str]:
        yield "1"


def main() -> None:
    held: list[Source] = [Words(), Numbers()]
    for source in held:
        for text in source.each():
            print(text)


if __name__ == "__main__":
    main()
