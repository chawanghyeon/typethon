import asyncio
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class User:
    name: str


@dataclass
class State:
    user: User | None


STATE = State(User("ann"))


async def forget() -> None:
    global STATE
    STATE.user = None


async def named() -> None:
    if STATE.user is not None:
        await asyncio.sleep(0)
        print(STATE.user.name)


async def lent(state: State) -> None:
    if state.user is not None:
        await asyncio.sleep(0)
        print(state.user.name)


def names() -> Iterator[str]:
    if STATE.user is not None:
        yield "first"
        yield STATE.user.name


async def main() -> None:
    task = asyncio.create_task(forget())
    await named()
    await lent(STATE)
    await task
    for name in names():
        print(name)


if __name__ == "__main__":
    asyncio.run(main())
