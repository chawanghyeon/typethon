from collections.abc import Generator


def echo(n: int) -> Generator[int, str, int]:
    yield n
    return n


def tick(n: int) -> Generator[int, None, int]:
    yield n
    return n


def missing(n: int) -> Generator[int, None, int]:
    yield n


def bare(n: int) -> Generator[int, None, int]:
    yield n
    if n > 1:
        return
    return n


def wrong(n: int) -> Generator[int, None, int]:
    yield n
    return "n"


def sends() -> None:
    it = tick(1)
    it.send(None)


def throws() -> None:
    it = tick(1)
    it.throw(ValueError("x"))


def closes() -> None:
    it = tick(1)
    print(next(it))
    it.close()


def main() -> None:
    pass


if __name__ == "__main__":
    main()
