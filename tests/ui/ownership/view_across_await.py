import asyncio
from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


async def pause() -> None:
    await asyncio.sleep(0)


async def run(users: list[User]) -> int:
    matching = [u for u in users if u.active]
    await pause()
    return len(matching)


async def main() -> None:
    print(await run([User("a", True)]))


if __name__ == "__main__":
    asyncio.run(main())
