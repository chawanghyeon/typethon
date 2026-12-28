import asyncio
from dataclasses import dataclass


@dataclass
class State:
    name: str | None
    calls: int


STATE = State(None, 0)


def fill() -> None:
    global STATE
    STATE.calls += 1
    STATE.name = "filled " * STATE.calls


async def fill_later() -> None:
    fill()


def forget() -> None:
    global STATE
    STATE.name = None


def shown(value: str | int | None) -> str:
    return "nothing" if value is None else f"<{value}>"


def lazy() -> str | int | None:
    if STATE.name is None:
        fill()
        return STATE.name
    return STATE.calls


def given() -> str:
    if STATE.name is None:
        fill()
        return shown(STATE.name)
    return "had one"


def unrelated() -> int | None:
    if STATE.name is None:
        print(shown(3))
        return STATE.name
    return STATE.calls


async def waited() -> str | int | None:
    if STATE.name is None:
        task = asyncio.create_task(fill_later())
        await asyncio.sleep(0)
        await task
        return STATE.name
    return len(STATE.name)


async def run() -> None:
    print(await waited())
    print(await waited())


def main() -> None:
    print(lazy())
    print(lazy())
    forget()
    print(given(), given())
    forget()
    print(unrelated())
    asyncio.run(run())
    print(unrelated())


if __name__ == "__main__":
    main()
