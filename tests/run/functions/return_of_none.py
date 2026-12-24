import asyncio
import functools
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def say(text: str) -> None:
    print("say", text)


def passed_on(text: str) -> None:
    return say(text)


def spoken(loud: bool, text: str) -> None:
    return say(text.upper()) if loud else None


def early(n: int) -> None:
    if n < 0:
        return say("negative")
    print("positive", n)


def either(loud: bool, text: str) -> None:
    return say(text) if loud else None


def kept_name(text: str | None) -> int | None:
    if text is None:
        return text
    return len(text)


def traced(function: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(function)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("before")
        return function(*args, **kwargs)

    return wrapper


@traced
def packed(value: int) -> None:
    print("packed", value)


@traced
def doubled(value: int) -> int:
    return value * 2


def twice(action: Callable[[str], None]) -> None:
    action("one")
    action("two")


async def pause(text: str) -> None:
    await asyncio.sleep(0)
    print("paused", text)


async def awaited(text: str) -> None:
    return await pause(text)


async def main() -> None:
    passed_on("a")
    spoken(True, "b")
    spoken(False, "c")
    either(True, "u")
    either(False, "v")
    print(kept_name(None), kept_name("abc"))
    early(-1)
    early(1)
    packed(3)
    print(doubled(4))
    twice(lambda t: say(t))  # noqa: PLW0108
    twice(lambda t: say(t) if t == "two" else None)
    twice(lambda t: None)
    await awaited("d")


if __name__ == "__main__":
    asyncio.run(main())
