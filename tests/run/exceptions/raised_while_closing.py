from collections.abc import Iterator


class Bad(Exception):
    def __init__(self, code: int) -> None:
        super().__init__("bad")
        self.code: int = code


def failing() -> Iterator[int]:
    try:
        yield 1
        yield 2
    finally:
        print("closing")
        raise Bad(7)


def events(n: int) -> Iterator[list[int]]:
    kept = [n] * 3
    try:
        yield [0]
    finally:
        print("last", kept)
        yield [n, n + 1]
        print("read to the end")


def nested(n: int) -> Iterator[list[int]]:
    kept = [n]
    try:
        try:
            yield [1]
        finally:
            yield [*kept, n]
    finally:
        print("outer", kept)


def main() -> None:
    for x in failing():
        print(x)
        break
    try:
        for x in failing():
            print(x)
    except Bad as e:
        print("caught", e.code)
    for e in events(3):
        print(e)
        break
    for e in events(4):
        print(e)
    for e in nested(6):
        print(e)
    for e in nested(5):
        print(e)
        break
    print("done")


if __name__ == "__main__":
    main()
