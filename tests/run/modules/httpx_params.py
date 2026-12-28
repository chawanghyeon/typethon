import asyncio

import httpx


async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    target = (await reader.readline()).split()[1]
    size = 0
    while (line := await reader.readline()) not in (b"\r\n", b""):
        name, _, value = line.decode().partition(":")
        size = int(value) if name.lower() == "content-length" else size
    await reader.readexactly(size)
    head = f"HTTP/1.1 200 OK\r\nContent-Length: {len(target)}\r\nConnection: close\r\n\r\n"
    writer.write(head.encode() + target)
    await writer.drain()
    writer.close()


async def ask() -> None:
    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    base = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    async with httpx.AsyncClient(trust_env=False) as client:
        print((await client.get(base + "/p?x=1")).text)
        print((await client.get(base + "/p?x=1#top", params={"y": 2})).text)
        print((await client.get(base + "/p?x=1", params={})).text)
        print((await client.get(base + "/p#a?b", params={"y": "?"})).text)
        print((await client.post(base + "/p?x=1", params={"y": 2}, files={"f": b"1"})).text)
    async with httpx.AsyncClient(params={"k": "v"}, base_url=base, trust_env=False) as client:
        print((await client.get("/p?x=1")).text)
        print((await client.get("/p?x=1", params={"k": 1, "z": 2})).text)
    async with httpx.AsyncClient(params={}, trust_env=False) as client:
        print((await client.get(base + "/p?x=1")).text)
    server.close()


def main() -> None:
    asyncio.run(ask())


if __name__ == "__main__":
    main()
