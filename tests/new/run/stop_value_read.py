from collections.abc import Generator


def count(n: int) -> Generator[int, None, str]:
    yield from range(n)
    return f"after {n}, a text long enough for the heap"


def again(n: int) -> Generator[int, None, str | None]:
    it = count(n)
    for x in it:
        yield x * 10
    late = yield from it
    return late


def main() -> None:
    it = count(1)
    while True:
        try:
            print(next(it))
        except StopIteration as stop:
            print(stop.value, stop.value)
            break
    try:
        next(it)
    except StopIteration as stop:
        print(stop.value)
    other = again(2)
    try:
        while True:
            print(next(other))
    except StopIteration as stop:
        if stop.value is None:
            print("nothing")


if __name__ == "__main__":
    main()
