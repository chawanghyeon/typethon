from collections.abc import Generator, Iterator


def counted(n: int) -> Generator[int, None, int]:
    total = 0
    for i in range(n):
        total += i
        yield i
    return total


def words(texts: list[str]) -> Generator[str, None, list[str]]:
    seen: list[str] = []
    for text in texts:
        seen.append(text.upper())
        yield text
    return seen


def found(xs: list[int], want: int) -> Generator[int, None, int | None]:
    for i, x in enumerate(xs):
        yield x
        if x == want:
            return i
    return None


def both() -> Generator[int, None, str]:
    first = yield from counted(3)
    second: int = yield from counted(4)
    first += yield from counted(2)
    return f"{first} {second}"


def again() -> Generator[int, None, str]:
    return (yield from both())


def shown() -> Iterator[int]:
    text = yield from again()
    print("text", text)
    at = yield from found([5, 6, 7], 6)
    print("at", at)
    at = yield from found([5], 9)
    print("at", at)
    none = yield from counted(0)
    print("none", none)


def listed(texts: list[str]) -> Iterator[str]:
    kept = yield from words(texts)
    kept.append("end")
    yield from kept
    yield from words(["dropped"])


def failing(xs: list[int]) -> Generator[int, None, int]:
    yield len(xs)
    return xs[5]


def guarded() -> Iterator[int]:
    try:
        got = yield from failing([1])
        print("got", got)
    except IndexError as e:
        print("caught", e)
    yield -1


def main() -> None:
    for x in shown():
        print(x)
    print(list(listed(["a", "b"])))
    print(list(guarded()))
    for word in words(["left", "early"]):
        print(word)
        break
    for word in words(["to", "the", "end"]):
        print(word)


if __name__ == "__main__":
    main()
