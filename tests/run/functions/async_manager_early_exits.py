import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from typethon import own


async def write(name: str, bad: str) -> None:
    await asyncio.sleep(0)
    if name == bad:
        raise ValueError("cannot commit " + name)


@asynccontextmanager
async def transaction(name: str, bad: str = "") -> AsyncGenerator[list[str], None]:
    rows: list[str] = []
    try:
        yield rows
        await write(name, bad)
        print("commit", name, rows)
    except ValueError as e:
        print("rollback", name, e)
        if name == "bad":
            raise
    finally:
        print("end", name)
    print("after", name)


@asynccontextmanager
async def checked(name: str) -> AsyncGenerator[None, None]:
    try:
        yield
    except ValueError as e:
        print("failed", name, e)
    else:
        print("passed", name)


@asynccontextmanager
async def both(name: str, logged: bool) -> AsyncGenerator[str, None]:
    async with checked(name), transaction(name + "-inner") as rows:
        rows.append("opened")
        if logged:
            print("open", name)
            yield name.upper()
            print("close", name)
        for word in ("one", "two"):
            if word == "two":
                break
            print("last", word)
    print("both end")


async def saves(name: str) -> int:
    async with transaction(name, "swallowed") as rows:
        rows.append(name)
        if name in ("early", "swallowed"):
            return len(rows)
        if name == "bad":
            raise ValueError("refused")
    return 0


async def text_of(name: str) -> str:
    async with both(name, len(name) < 3) as shown:
        for letter in "xyz":
            async with checked(letter):
                if letter == name:
                    return shown + letter
                if letter == "z":
                    raise ValueError("last")
        print("no letter")
    return "none"


async def visits(names: list[str]) -> None:
    for name in names:
        async with checked(name):
            if name == "skip":
                continue
            if name == "stop":
                break
            if name == "bad":
                raise ValueError("inside")
            print("body", name)


async def items(names: own[list[str]]) -> AsyncIterator[str]:
    for name in names:
        async with transaction(name):
            if name == "skip":
                continue
            yield name
            if name == "stop":
                return


async def run() -> None:
    for name in ("late", "early", "swallowed", "bad"):
        try:
            print(await saves(name))
        except ValueError as e:
            print("caught", e)
    for name in ("y", "yy"):
        print(await text_of(name))
    await visits(["a", "skip", "bad", "stop", "never"])
    names = ["a", "skip", "stop", "never"]
    print([name async for name in items(names)])


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
