import asyncio
from collections.abc import Awaitable, Callable


class Settings:
    def __init__(self) -> None:
        self.url: str = "first"


SETTINGS = Settings()


async def fetch(url: str) -> str:
    await asyncio.sleep(0)
    return url


async def call(f: Callable[[], Awaitable[str]]) -> str:
    return await f()


async def main() -> None:
    print(await call(lambda: fetch(SETTINGS.url)))


if __name__ == "__main__":
    asyncio.run(main())
