import asyncio


def shown(e: Exception) -> str:
    context = e.__context__
    return "no context" if context is None else repr(context)


async def waits() -> None:
    try:
        try:
            raise ValueError("first task")
        except ValueError:
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            raise RuntimeError("late")  # noqa: B904
    except RuntimeError as e:
        print("waits", shown(e))


async def raises() -> None:
    try:
        raise KeyError("second task")
    except KeyError as e:
        print("raises", shown(e))


async def kept(n: int) -> list[int]:
    try:
        return [n, n]
    finally:
        await asyncio.sleep(0)
        if n > 0:
            raise ValueError("after the value")


async def main() -> None:
    await asyncio.gather(waits(), raises())
    print(await kept(0))
    try:
        print(await kept(1))
    except ValueError as e:
        print("caught", e)


if __name__ == "__main__":
    asyncio.run(main())
