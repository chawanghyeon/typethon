import asyncio


class State:
    def __init__(self) -> None:
        self.items: list[int] = [1]
        self.spare: list[int] = [2]


STATE = State()


async def turn() -> None:
    global STATE
    STATE.items, STATE.spare = STATE.spare, STATE.items


async def show(items: list[int]) -> None:
    await asyncio.sleep(0)
    print(items)


async def main() -> None:
    task = asyncio.create_task(turn())
    await show(STATE.items)
    await task


if __name__ == "__main__":
    asyncio.run(main())
