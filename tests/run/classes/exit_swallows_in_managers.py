import asyncio
from collections.abc import AsyncGenerator, Generator, Iterator
from contextlib import asynccontextmanager, contextmanager


class Quiet:
    def __init__(self, word: str) -> None:
        self.word: str = word

    def __enter__(self) -> None:
        print("in", self.word)

    def __exit__(self, kind: object, exc: BaseException | None, tb: object) -> bool:
        print("out", self.word, exc)
        return exc is not None and self.word in str(exc)


class Calm:
    async def __aenter__(self) -> None:
        await asyncio.sleep(0)

    async def __aexit__(self, kind: object, exc: BaseException | None, tb: object) -> bool:
        await asyncio.sleep(0)
        print("calm", exc)
        return isinstance(exc, ValueError)


def quiet(word: str) -> Quiet:
    return Quiet(word + "!")


class Service:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def guard(self) -> Quiet:
        return Quiet(self.name)


@contextmanager
def direct(word: str) -> Generator[None]:
    with Quiet(word):
        yield
    print("after direct")


@contextmanager
def made(word: str) -> Generator[int]:
    with quiet(word):
        yield 1
    print("after made")


@contextmanager
def by_method(service: Service) -> Generator[int]:
    with service.guard():
        yield 1
    print("after method")


@contextmanager
def two(word: str) -> Generator[int]:
    with direct("one"), Quiet(word):
        yield 2
    print("after two")


@contextmanager
def given(quiet_one: Quiet) -> Generator[int]:
    try:
        with quiet_one:
            yield 3
    finally:
        print("finally")


@asynccontextmanager
async def calm(name: str) -> AsyncGenerator[str]:
    print("calm in")
    async with Calm():
        yield name
    print("calm out")


def items(service: Service) -> Iterator[int]:
    with Quiet("two"):
        yield 1
        yield 2
        raise ValueError("two many")
    yield 3


def number(text: str) -> int | None:
    with Quiet("invalid"):
        return int(text)
    return None


def total(texts: list[str]) -> int:
    n = 0
    for text in texts:
        with Quiet("invalid"):
            n += int(text)
            continue
        n += 1000
    return n


def swallowed(call: int) -> None:
    service = Service("svc")
    if call == 0:
        with direct("d"):
            raise ValueError("d")
    elif call == 1:
        with made("m"):
            raise ValueError("m!")
    elif call == 2:
        with by_method(service):
            raise ValueError("svc")
    elif call == 3:
        with two("t"):
            raise ValueError("t")
    elif call == 4:
        with two("t"):
            raise ValueError("one")
    elif call == 5:
        with given(Quiet("g")):
            raise ValueError("g")
    elif call == 6:
        with made("n") as number_made:
            raise ValueError(f"n! {number_made}")
    else:
        with given(Quiet("g")):
            raise ValueError("other")


async def soft() -> None:
    async with calm("c") as name:
        raise ValueError(name)
    print("still here")
    async with calm("k") as name:
        raise KeyError(name)


def main() -> None:
    for call in range(8):
        try:
            swallowed(call)
            print("ok", call)
        except ValueError as e:
            print("out", call, e)
    print(list(items(Service("x"))))
    print(number("3"), number("x"))
    print(total(["1", "x", "2"]))
    try:
        asyncio.run(soft())
    except KeyError as e:
        print("key", e)


if __name__ == "__main__":
    main()
