import asyncio
from dataclasses import dataclass


@dataclass
class Job:
    name: str
    run: asyncio.Task[int]


@dataclass
class Batch:
    jobs: list[Job]
    last: asyncio.Task[int] | None = None


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n * 2


async def main() -> None:
    batch = Batch([Job(name, asyncio.create_task(work(len(name)))) for name in ("a", "bb")])
    batch.last = asyncio.create_task(work(5))
    print(batch.last is not None, [job.name for job in batch.jobs], batch.jobs[0].run.done())
    await asyncio.sleep(0.01)
    print([job.run.done() for job in batch.jobs])
    print(batch.jobs[0] == batch.jobs[1], batch.jobs[0] == batch.jobs[0], batch.jobs[0].run == batch.jobs[1].run)


if __name__ == "__main__":
    asyncio.run(main())
