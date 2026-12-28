import asyncio

import httpx


async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    target = (await reader.readline()).split()[1]
    cookie = b"none"
    while True:
        line = await reader.readline()
        if line in (b"\r\n", b""):
            break
        if line.lower().startswith(b"cookie:"):
            cookie = line.strip()
    body = target + b" " + cookie
    head = f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n"
    if target.startswith(b"/set/"):
        head += "Set-Cookie: near=1\r\nSet-Cookie: named=2; Path=/a|b[1]\r\n"
    writer.write(head.encode() + b"\r\n" + body)
    await writer.drain()
    writer.close()


async def ask() -> None:
    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    base = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    async with httpx.AsyncClient(trust_env=False) as client:
        for target in ("/set/x|y/z", "/set/x|y/w?a=/b", "/a|b[1]", "/a|b[1]/c", "/a|b[1]c", "/set/x"):
            print((await client.get(base + target)).text)
        print([(cookie.name, cookie.path) for cookie in client.cookies.jar])
    server.close()


def main() -> None:
    asyncio.run(ask())


if __name__ == "__main__":
    main()
