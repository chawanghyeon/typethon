import asyncio
from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager, contextmanager


class Draft:
    def __init__(self, title: str) -> None:
        self.title: str = title
        self.lines: list[str] = []


@contextmanager
def drafting(title: str, lines: int = 1) -> Generator[Draft]:
    draft = Draft(title)
    yield draft
    print(draft.title, len(draft.lines) >= lines)


@asynccontextmanager
async def timed(n: int) -> AsyncIterator[int]:
    yield n


async def run() -> None:
    async with timed("3") as t:
        print(t)


def main() -> None:
    with drafting(b"one") as d:
        d.lines.append("x")
    with drafting("two", lines="2") as d:
        d.lines.append("y")
    asyncio.run(run())


if __name__ == "__main__":
    main()
