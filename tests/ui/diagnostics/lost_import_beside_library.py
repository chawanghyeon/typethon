import asyncio
from typing import SupportsInt, Self


class A:
    def me(self) -> Self:
        return self


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async for line in reader:
        writer.write(line)


async def main() -> None:
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    server.close()


if __name__ == "__main__":
    asyncio.run(main())
