import asyncio
import sys


async def watchdog() -> None:
    await asyncio.sleep(0.01)
    print("stopping")
    sys.exit(0)


async def main() -> None:
    task = asyncio.create_task(watchdog())
    try:
        await asyncio.sleep(0.2)
        print("still running", task.done())
    finally:
        print("main cleans up")


if __name__ == "__main__":
    asyncio.run(main())
