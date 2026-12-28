import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager


@asynccontextmanager
async def timed(name: str) -> AsyncGenerator[int, None]:
    print("start", name)
    yield len(name)

    def line(word: str) -> str:
        return f"{word} {name}"

    await asyncio.sleep(0)
    print(line("end"), line("of"))


@asynccontextmanager
async def counted(name: str) -> AsyncGenerator[str, None]:
    def shown(count: int) -> str:
        return f"{name}{count}"

    try:
        yield shown(0)

        def left(count: int) -> str:
            return shown(count + 1)

        print("left", left(0))
    finally:
        print("ending")

        def ended(mark: str) -> str:
            return mark + shown(9)

        print(ended("*"))
    print(left(1), ended("!"))


async def find(names: list[str], wanted: str) -> int:
    for at, name in enumerate(names):
        async with timed(name) as size, counted(name) as first:
            if name == "skip":
                continue
            if name == wanted:
                return at * 10 + size
            print("looked at", first)
    return -1


async def run() -> None:
    names = ["one", "skip", "three", "four"]
    print(await find(names, "three"))
    print(await find(names, "none"))


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
