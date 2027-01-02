import asyncio
import re
from collections.abc import Callable


def filter(text: str) -> list[str]:
    return [text, text]


def find(pattern: re.Pattern, text: str) -> re.Match | None:
    return pattern.search(text)


class Words:
    def __init__(self) -> None:
        self.rule: re.Pattern = re.compile(r"\w+")


async def held(gate: asyncio.Semaphore) -> bool:
    async with gate:
        return gate.locked()


async def run() -> None:
    gate = asyncio.BoundedSemaphore(1)
    print(await held(gate), await held(asyncio.Semaphore(2)))
    try:
        gate.release()
    except ValueError as e:
        print(e)


def main() -> None:
    f = filter("a")
    for x in f:
        print(x)
    print(sorted(filter("b")))
    found = find(re.compile("b+"), "abbc")
    if found is not None:
        print(found.group(), found.span())
    print(Words().rule.findall("a bc"))
    asyncio.run(run())


if __name__ == "__main__":
    main()
