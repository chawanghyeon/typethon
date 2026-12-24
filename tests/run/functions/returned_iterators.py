from collections.abc import Iterator


class Views:
    def __init__(self) -> None:
        self.table: dict[str, int] = {"a": 1, "b": 2}
        self.items: list[int] = [3, 4]

    def doubled(self) -> Iterator[int]:
        yield from (x * 2 for x in self.items if x)

    def paired(self) -> Iterator[tuple[int, str]]:
        yield from zip(self.items, self.table, strict=True)

    def texts(self) -> Iterator[str]:
        yield from map(str, self.items)

    def backward(self) -> Iterator[int]:
        yield from reversed(self.items)

    def numbered(self) -> Iterator[tuple[int, str]]:
        yield from enumerate(self.table)

    def large(self) -> Iterator[int]:
        yield from filter(lambda x: x > 3, self.items)

    def entries(self) -> Iterator[tuple[str, int]]:
        yield from self.table.items()

    def keys(self) -> Iterator[str]:
        return iter(self.table)

    def sums(self) -> Iterator[int]:
        return (x + y for x in self.items if x > 3 for y in range(x) if y % 2 if y)

    def shown(self) -> Iterator[str]:
        return map(lambda x: str(x + 1), self.items)

    def counted(self) -> Iterator[tuple[int, int]]:
        return zip(self.items, range(5), strict=False)

    def shadowed(self) -> Iterator[int]:
        x = "outer"
        yield from (x for x in self.items)
        print(x)


def main() -> None:
    views = Views()
    print(
        list(views.doubled()),
        list(views.paired()),
        list(views.texts()),
        list(views.backward()),
        list(views.numbered()),
        list(views.large()),
        list(views.entries()),
        list(views.keys()),
        list(views.sums()),
        list(views.shown()),
        list(views.counted()),
        list(views.shadowed()),
    )


if __name__ == "__main__":
    main()
