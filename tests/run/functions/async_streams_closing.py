import asyncio


async def serves(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    await reader.read()
    writer.close()


async def drained(writer: asyncio.StreamWriter) -> str:
    try:
        await writer.drain()
    except ConnectionResetError as error:
        return f"reset {error}"
    return "drained"


async def of_a_socket() -> None:
    server = await asyncio.start_server(serves, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"last")
    print(await drained(writer))
    writer.close()
    print(await drained(writer))
    print(await reader.read(), writer.is_closing())
    await writer.wait_closed()
    server.close()
    await server.wait_closed()


async def of_a_child() -> None:
    child = await asyncio.create_subprocess_exec("cat", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
    given, shown = child.stdin, child.stdout
    assert given is not None
    assert shown is not None
    given.write(b"last")
    given.close()
    print(await drained(given))
    print(await drained(given))
    await given.wait_closed()
    print(await shown.read(), await child.wait())


async def main() -> None:
    await of_a_socket()
    await of_a_child()


if __name__ == "__main__":
    asyncio.run(main())
