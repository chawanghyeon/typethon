from collections.abc import Generator


def tick(n: int) -> Generator[int, None, str]:
    yield from range(n)
    return f"after {n}"


def parts(texts: list[str]) -> Generator[str, None, list[str]]:
    yield from texts
    return [text * 2 for text in texts]


def stepped() -> None:
    it = tick(2)
    while True:
        try:
            print(next(it))
        except StopIteration as stop:
            print("value", stop.value)
            break
    try:
        print(next(it))
    except StopIteration as stop:
        print("again", stop.value)


def drained() -> None:
    it = tick(1)
    for x in it:
        print(x)
    try:
        print(next(it))
    except StopIteration as stop:
        print("drained", stop.value)


def held() -> None:
    texts = ["a", "b"]
    it = parts(texts)
    try:
        while True:
            print(next(it))
    except StopIteration as stop:
        if stop.value is not None:
            print(len(stop.value), stop.value)


def rest() -> Generator[int, None, str]:
    it = tick(3)
    yield next(it) * 10
    got = yield from it
    more = yield from it
    return f"{got} {more}"


def main() -> None:
    stepped()
    drained()
    held()
    it = rest()
    try:
        while True:
            print(next(it))
    except StopIteration as stop:
        print(stop.value)
    print(next(tick(0), -1))


if __name__ == "__main__":
    main()
