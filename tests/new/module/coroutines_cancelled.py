import asyncio


async def _sleeper(name: str) -> None:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError as e:
        print(name, "inner", e.args)
        raise


async def joined() -> None:
    t = asyncio.create_task(_sleeper("task"))
    try:
        await t
    except asyncio.CancelledError as e:
        print("outer", e.args)
        raise


async def gathered() -> None:
    try:
        await asyncio.gather(_sleeper("a"), _sleeper("b"))
    except asyncio.CancelledError as e:
        print("gather", e.args)
        raise


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
