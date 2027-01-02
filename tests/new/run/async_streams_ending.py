import asyncio
import contextlib


async def greedy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    total = 0
    while True:
        block = await reader.read(1000)
        if not block:
            break
        total += len(block)
    writer.write(str(total).encode())
    writer.write_eof()
    await writer.drain()
    writer.close()


async def big(port: int, size: int) -> str:
    reader, writer = await asyncio.open_connection("localhost", port)
    writer.write(b"x" * size)
    writer.writelines([b"ab", b"cd"])
    await writer.drain()
    writer.write_eof()
    answer = await reader.read()
    writer.close()
    await writer.wait_closed()
    return answer.decode()


async def broken(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    await reader.readline()
    raise ValueError("no")


async def resets(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    data = await reader.readexactly(200000)
    print("exactly", len(data), data[-3:])
    writer.transport.abort()


async def forever(server: asyncio.Server) -> None:
    try:
        await server.serve_forever()
    except asyncio.CancelledError:
        print("stopped serving", server.is_serving())
        raise


async def main() -> None:
    async with await asyncio.start_server(greedy, "localhost", 0) as server:
        port = server.sockets[0].getsockname()[1]
        print(len(server.sockets) >= 1)
        async with await asyncio.start_server(greedy, "127.0.0.1", 0) as one:
            port = one.sockets[0].getsockname()[1]
            print(await asyncio.gather(*[big(port, n) for n in (0, 10, 3000000)]))
    async with await asyncio.start_server(broken, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"line\n")
        print("after an error", await reader.read())
        writer.close()
    server = await asyncio.start_server(resets, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"a" * 199997 + b"end")
    print(await reader.read(10))
    writer.close()
    task = asyncio.create_task(forever(server))
    await asyncio.sleep(0)
    try:
        await server.serve_forever()
    except RuntimeError as error:
        print(str(error).endswith("is already being awaited on serve_forever()"))
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    try:
        await asyncio.open_connection("no-such-host.invalid", 80)
    except OSError as error:
        print(type(error).__name__)
    first = asyncio.create_task(asyncio.open_connection("localhost", port))
    try:
        await first
    except OSError as error:
        print("refused", "Connect call failed" in str(error))
    try:
        await asyncio.wait_for(reader.readline(), 0.05)
    except TimeoutError:
        print("late")
    own = asyncio.StreamReader()
    own.feed_data(b"one\ntwo")
    own.feed_eof()
    print(await own.readline(), await own.readline(), own.at_eof())


if __name__ == "__main__":
    asyncio.run(main())
