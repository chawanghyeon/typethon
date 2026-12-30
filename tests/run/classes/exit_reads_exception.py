import asyncio
from types import TracebackType
from typing import Self

from typethon import inout


class Kept:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self: inout[Self], exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> bool:
        if exc_type is None:
            self.seen.append("fine")
            return False
        self.seen.append(f"{exc_type.__name__}: {exc}")
        return issubclass(exc_type, ValueError)


class Quiet:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> str:
        return self.name

    def __exit__(self, kind: object, error: BaseException | None, trace: object) -> bool | None:
        if error and str(error) == self.name:
            print("quiet about", error)
            return True
        if isinstance(error, KeyError):
            return True
        return None


class Told:
    def __enter__(self) -> None:
        print("start")

    def __exit__(self, kind: object, error: BaseException | None, trace: object) -> None:
        if error is not None:
            print("failed with", type(error).__name__, repr(error), kind is None, kind and 3 > 2)
        else:
            print("ended", trace is None)


class Tried:
    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, kind: object, error: BaseException | None, trace: object) -> bool:
        await asyncio.sleep(0)
        print("async", error)
        return isinstance(error, (ValueError, KeyError))


def number(text: str) -> int:
    with Kept() as kept:
        return int(text)
    print(kept.seen)
    return -1


def looped() -> None:
    for name in ("a", "b", "c"):
        with Quiet(name) as given:
            if name == "b":
                continue
            raise ValueError(given)
        print("after", name)


async def later() -> None:
    async with Tried():
        raise ValueError("x")
    async with Tried():
        print("in")
    try:
        async with Tried():
            raise OSError("no")
    except OSError as e:
        print("out", e)


def main() -> None:
    print(number("3"), number("x"))
    looped()
    kept = Kept()
    with kept:
        pass
    try:
        with kept:
            raise TypeError("wrong")
    except TypeError as e:
        print(e, kept.seen)
    try:
        with Told():
            raise LookupError("gone")
    except LookupError as e:
        print("caught", e)
    with Told():
        pass
    table = {"a": 1}
    with Quiet("z"):
        print(table["b"])
    asyncio.run(later())


if __name__ == "__main__":
    main()
