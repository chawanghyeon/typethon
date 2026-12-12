from collections.abc import Iterator


def checked(xs: list[int]) -> Iterator[int]:
    for x in xs:
        if x < 0:
            raise ValueError(f"negative: {x}")
        yield x


def guarded(names: list[str]) -> Iterator[str]:
    kept = [n.upper() for n in names]
    try:
        yield from kept
    except Exception:
        print("never runs when the loop stops early")
    print("runs only when the loop ends")


def lines(texts: list[str]) -> Iterator[str]:
    for t in texts:
        for part in guarded(t.split()):
            yield part + "!"


def inner() -> Iterator[int]:
    yield 1


def leaky() -> Iterator[int]:
    it = inner()
    yield next(it)
    yield next(it)


def stopped_early() -> None:
    try:
        for x in checked([1, 2, -3, 4]):
            print(x)
    except ValueError as e:
        print("caught", e)
    for name in guarded(["a", "b", "c"]):
        if name == "B":
            break
        print(name)
    for name in guarded(["z"]):
        print(name)


def exhausted() -> None:
    it = inner()
    print(next(it))
    try:
        print(next(it))
    except StopIteration:
        print("exhausted")
    try:
        for v in leaky():
            print(v)
    except RuntimeError as e:
        print("runtime", e)


def left_waiting() -> None:
    names = ["q", "r"]
    numbers = [5]
    waiting = checked(numbers)
    if len(numbers) > 5:
        print(next(waiting))
    started = guarded(names)
    print(next(started))


def nested() -> None:
    for line in lines(["a b", "c d"]):
        print(line)
        if line == "C!":
            break
    try:
        for line in lines(["x y"]):
            raise KeyError(line)
    except KeyError as e:
        print("key", e)


def main() -> None:
    stopped_early()
    exhausted()
    left_waiting()
    nested()


if __name__ == "__main__":
    main()
