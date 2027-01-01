from collections.abc import Iterator

LOG: list[str] = ["x", "y"]


class Loud:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global LOG
        LOG.append(self.name)


def each() -> Iterator[int]:
    held = Loud("held")
    yield 1
    print(held.name)
    yield 2


def main() -> None:
    it = each()
    print(next(it))
    for one in LOG:
        it = each()
        print(one, next(it))
        if len(LOG) > 6:
            break
    print(LOG)


if __name__ == "__main__":
    main()
