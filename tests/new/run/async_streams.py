import asyncio


async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while True:
        data = await reader.read(100)
        if not data:
            break
        writer.write(data.upper())
        await writer.drain()
    writer.close()
    await writer.wait_closed()


async def lines(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async for line in reader:
        words = line.decode().split()
        if words[0] == "add":
            total = sum(int(w) for w in words[1:])
            writer.write(f"{total}\n".encode())
        elif words[0] == "quit":
            writer.writelines([b"bye", b" ", b"now\n"])
            break
        else:
            writer.write(b"unknown " + words[0].encode() + b"\n")
        await writer.drain()
    writer.close()


async def echo_client(port: int) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    host, number = writer.get_extra_info("peername")
    print(host, number == port, writer.is_closing())
    writer.write(b"hello ")
    writer.write(b"world")
    print(await reader.readexactly(11))
    writer.write_eof()
    print(await reader.read(), reader.at_eof())
    writer.close()
    print(writer.is_closing())
    await writer.wait_closed()


async def line_client(port: int) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    for command in ["add 1 2 3", "sub 1", "quit"]:
        writer.write(command.encode() + b"\n")
        await writer.drain()
        print((await reader.readline()).decode().rstrip())
    print(await reader.readline(), reader.at_eof())
    writer.close()
    await writer.wait_closed()


async def ragged(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    writer.write(b"one;two;" + b"x" * 40 + b"\nshort")
    await writer.drain()
    writer.close()


async def ragged_client(port: int) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=16)
    print(await reader.readuntil(b";"), await reader.readuntil(b";"))
    try:
        await reader.readline()
    except ValueError as e:
        print("ValueError", str(e).startswith("Separator is"))
    writer.close()
    await writer.wait_closed()


async def cut_client(port: int) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    print(len(await reader.readline()))
    try:
        await reader.readexactly(10)
    except asyncio.IncompleteReadError as e:
        print(e, e.partial, e.expected)
    try:
        await reader.readuntil(b"\n")
    except EOFError as e:
        print(e)
    try:
        await reader.readexactly(-1)
    except ValueError as e:
        print(e)
    try:
        await reader.readuntil(b"")
    except ValueError as e:
        print(e)
    writer.close()
    await writer.wait_closed()


async def port_of(server: asyncio.Server) -> int:
    await asyncio.sleep(0)
    return server.sockets[0].getsockname()[1]


async def main() -> None:
    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    print(server.is_serving(), len(server.sockets), server.sockets[0].getsockname()[0])
    async with server:
        port = await port_of(server)
        await echo_client(port)
        await asyncio.gather(echo_client(port))
    print(server.is_serving(), len(server.sockets))
    async with await asyncio.start_server(lines, host="127.0.0.1", port=0) as talking:
        await line_client(await port_of(talking))
    async with await asyncio.start_server(ragged, "127.0.0.1", 0, backlog=5) as rough:
        port = await port_of(rough)
        await ragged_client(port)
        await cut_client(port)
    try:
        await asyncio.open_connection("127.0.0.1", port)
    except ConnectionRefusedError as e:
        print("refused", isinstance(e, OSError))
    try:
        await asyncio.open_connection("127.0.0.1", port, limit=0)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
