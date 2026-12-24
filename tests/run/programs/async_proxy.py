import asyncio
from typing import Self

from typethon import inout


class Counter:
    def __init__(self) -> None:
        self.up: int = 0
        self.down: int = 0


class Upstream:
    def __init__(self) -> None:
        self.port: int = 0
        self.seen: list[str] = []

    async def serve(self: inout[Self], reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        name = (await reader.readline()).decode().strip()
        size = int(await reader.readline())
        body = await reader.readexactly(size)
        self.seen.append(name)
        writer.write(f"{name} sent {len(body)}\n".encode())
        writer.write(body[::-1])
        writer.write_eof()
        await reader.read()
        writer.close()
        await writer.wait_closed()


UPSTREAM = Upstream()
COUNTER = Counter()


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, up: bool) -> None:
    global COUNTER
    while True:
        data = await reader.read(65536)
        if not data:
            break
        if up:
            COUNTER.up += len(data)
        else:
            COUNTER.down += len(data)
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def forward(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    far_reader, far_writer = await asyncio.open_connection("127.0.0.1", UPSTREAM.port)
    await asyncio.gather(pump(reader, far_writer, True), pump(far_reader, writer, False))
    far_writer.close()
    await far_writer.wait_closed()
    writer.close()
    await writer.wait_closed()


async def send(port: int, name: str, size: int) -> str:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"{name}\n{size}\n".encode())
    for start in range(0, size, 50000):
        writer.write(b"ab" * (min(50000, size - start) // 2))
        await writer.drain()
    head = await reader.readline()
    back = await reader.read()
    writer.close()
    await writer.wait_closed()
    return f"{head.decode().strip()}, back {len(back)} {back[:4].decode()}"


async def main() -> None:
    global UPSTREAM
    upstream = await asyncio.start_server(UPSTREAM.serve, "127.0.0.1", 0)
    UPSTREAM.port = upstream.sockets[0].getsockname()[1]
    proxy = await asyncio.start_server(forward, "127.0.0.1", 0)
    port = proxy.sockets[0].getsockname()[1]
    for answer in await asyncio.gather(send(port, "small", 10), send(port, "large", 1000000), send(port, "empty", 0)):
        print(answer)
    proxy.close()
    await proxy.wait_closed()
    upstream.close()
    await upstream.wait_closed()
    print(sorted(UPSTREAM.seen), COUNTER.up, COUNTER.down)


if __name__ == "__main__":
    asyncio.run(main())
