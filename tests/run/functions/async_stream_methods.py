import asyncio
from typing import Self

from typethon import inout


class Counter:
    def __init__(self, label: str) -> None:
        self.label: str = label
        self.seen: int = 0

    async def serve(self: inout[Self], reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        line = await reader.readline()
        self.seen += 1
        writer.write(f"{self.label} {self.seen} {line.decode().strip()}\n".encode())
        await writer.drain()
        writer.close()


counter = Counter("shared")
unnamed = Counter("unnamed")


async def listen() -> asyncio.Server:
    global counter
    return await asyncio.start_server(counter.serve, "127.0.0.1", 0)


async def ask(port: int, text: str) -> str:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"{text}\n".encode())
    await writer.drain()
    answer = await reader.readline()
    writer.close()
    return answer.decode().strip()


async def main() -> None:
    global counter, unnamed
    server = await asyncio.start_server(counter.serve, "127.0.0.1", 0)
    port: int = server.sockets[0].getsockname()[1]
    print(await ask(port, "a"))
    print(await ask(port, "b"))
    server.close()
    print(counter.seen)

    listening = await listen()
    port = listening.sockets[0].getsockname()[1]
    print(await ask(port, "c"))
    listening.close()
    print(counter.seen)

    apart = await asyncio.start_server(unnamed.serve, "127.0.0.1", 0)
    port = apart.sockets[0].getsockname()[1]
    print(await ask(port, "d"))
    apart.close()
    print(unnamed.seen)


if __name__ == "__main__":
    asyncio.run(main())
