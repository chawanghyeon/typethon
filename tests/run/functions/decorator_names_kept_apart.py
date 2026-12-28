import asyncio
import functools
from collections.abc import Awaitable, Callable, Iterator
from typing import ParamSpec, Self, TypeVar

from typethon import inout

P = ParamSpec("P")
R = TypeVar("R")

level = 7
width = 6
fill = "."
LIMIT: int = 2


def clean(text: str) -> str:
    return "[" + text.strip() + "]"


def loud(text: str) -> str:
    return text.upper()


def noted(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("module level", level)
        return func(*args, **kwargs)

    return wrapper


def cleaned(func: Callable[P, str]) -> Callable[P, str]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
        return clean(func(*args, **kwargs))

    return wrapper


def boxed(size: int, mark: str) -> Callable[[Callable[P, str]], Callable[P, str]]:
    def decorator(func: Callable[P, str]) -> Callable[P, str]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
            width = "<"
            marks = [fill + mark for fill in ["a", "b"]]
            return width + func(*args, **kwargs).ljust(size, mark) + ">" + "".join(marks)

        return wrapper

    return decorator


def limited(most: int) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        calls = 0

        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            nonlocal calls
            calls += 1
            if calls > most:
                raise RuntimeError(f"call {calls} of {most}")
            return func(*args, **kwargs)

        return wrapper

    return decorator


def stepped(func: Callable[P, Iterator[int]]) -> Callable[P, Iterator[int]]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> Iterator[int]:
        yield level
        yield from func(*args, **kwargs)

    return wrapper


def awaited(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("await at", level)
        return await func(*args, **kwargs)

    return wrapper


def told(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        def shown(text: str) -> str:
            return f"<{text}>"

        match width + 1:
            case 1:
                print("one")
            case other:
                print(shown("told"), other)
        return func(*args, **kwargs)

    return wrapper


@noted
def save(name: str, level: int) -> str:
    return f"{name} at {level}"


@noted
def count(*level: int, sep: str = "-", **width: int) -> str:
    return sep.join([str(n) for n in level]) + str(len(width))


@noted
@cleaned
@noted
def both(clean: str, *, level: int = 1) -> str:
    return clean * level


@cleaned
def joined(words: list[str], clean: Callable[[str], str]) -> str:
    return " " + " ".join([clean(word) for word in words]) + " "


@boxed(width, fill)
def cell(text: str, width: int, fill: str = "*") -> str:
    return text.center(width, fill)


@boxed(width, mark=fill)
def plain(text: str) -> str:
    return text


@told
def pick(other: str, shown: str) -> str:
    return other + shown


@limited(LIMIT)
def double(n: int) -> int:
    return n * 2


@stepped
def below(level: int) -> Iterator[int]:
    yield from range(level)


@awaited
async def later(level: int) -> int:
    await asyncio.sleep(0)
    return level + 1


class Meter:
    def __init__(self) -> None:
        self.total: int = 0

    @noted
    def add(self: inout[Self], level: int, times: int = 1) -> int:
        self.total += level * times
        return self.total


def raise_limit(n: int) -> None:
    global LIMIT
    LIMIT = n


def main() -> None:
    print(save("b", 1), save("c", level=2))
    print(count(1, 2, sep="+", a=3), count())
    print(both("x"), both("y", level=3))
    print(joined(["two", "three"], loud))
    print(joined(["four"], clean=lambda word: word * 2))
    print(plain("ab"), cell("ab", 4), cell("x", 3, fill="-"))
    print(double(1), LIMIT)
    print(pick("a", shown="b"))
    raise_limit(50)
    for n in range(2, 4):
        try:
            print(double(n))
        except RuntimeError as e:
            print("refused", e, LIMIT)
    print(list(below(3)))
    print(asyncio.run(later(level=4)))
    meter = Meter()
    print(meter.add(2))
    print(meter.add(3, times=2), meter.total)


if __name__ == "__main__":
    main()
