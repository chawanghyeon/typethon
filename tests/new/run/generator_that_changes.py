from collections.abc import Iterator
from typethon import inout

LOG: list[int] = []

def drained(xs: inout[list[int]]) -> Iterator[int]:
    global LOG
    while xs:
        LOG.append(1)
        yield xs.pop()

def main() -> None:
    stack = [1, 2]
    other = [1]
    for x in drained(stack):
        print(x, len(other), len(LOG))
    print(len(stack))
    it = drained(other)
    print(next(it, 0))
    del it
    print(other)

if __name__ == "__main__":
    main()
