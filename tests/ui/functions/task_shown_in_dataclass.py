import asyncio
from dataclasses import dataclass


@dataclass
class Job:
    name: str
    run: asyncio.Task[int]


async def work(n: int) -> int:
    return n


async def main() -> None:
    job = Job("a", asyncio.create_task(work(1)))
    print(job)


if __name__ == "__main__":
    asyncio.run(main())
