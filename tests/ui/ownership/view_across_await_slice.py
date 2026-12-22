import asyncio
from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


async def pause() -> None:
    await asyncio.sleep(0)


async def run(users: list[User]) -> int:
    top = users[:1]
    await pause()
    return len(top)


async def main() -> None:
    print(await run([User("a", [])]))


if __name__ == "__main__":
    asyncio.run(main())
