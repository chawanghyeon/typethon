import asyncio


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n


class Job:
    def __init__(self) -> None:
        self.run: asyncio.Task[int] | None = None
        self.count: int = 0

    async def result(self) -> int:
        return await self.run

    async def counted(self) -> int:
        return await self.count


async def main() -> None:
    job = Job()
    job.run = asyncio.create_task(work(1))
    print(await job.result(), await job.counted())


if __name__ == "__main__":
    asyncio.run(main())
