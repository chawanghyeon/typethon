import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager
async def framed(text: str) -> AsyncIterator[str]:
    def line(text: str, *, size: int = 1) -> str:
        return f"<{text * size}>"

    def both(size: int) -> str:
        return line(text=text, size=size) + line("-", size=size)

    print(line(text="open", size=1))
    await asyncio.sleep(0)
    yield both(size=2)
    print(line(text="shut"), " ".join([line(size=n, text="z") for n in range(3)]))


async def run() -> None:
    text = "outside"
    async with framed("ab") as size:
        print(size, text)
    async with framed(text="c") as size:
        print(size)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
