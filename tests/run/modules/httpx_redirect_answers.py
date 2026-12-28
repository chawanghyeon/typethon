import asyncio

import httpx


async def status(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    line = await reader.readline()
    while await reader.readline() not in (b"\r\n", b""):
        pass
    code, _, place = line.split()[1].decode().strip("/").partition("/")
    moved = f"Location: /{place}\r\n" if place != "" else ""
    writer.write(f"HTTP/1.1 {code} Shown\r\n{moved}Content-Length: 0\r\nConnection: close\r\n\r\n".encode())
    await writer.drain()
    writer.close()


async def ask() -> None:
    server = await asyncio.start_server(status, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    async with httpx.AsyncClient(trust_env=False) as client:
        for code in ("200", "300", "300/next", "302", "302/next", "304", "304/next", "308/next", "404/next"):
            r = await client.get(f"http://127.0.0.1:{port}/{code}")
            print(code, r.is_redirect, r.has_redirect_location)
    server.close()


def main() -> None:
    asyncio.run(ask())


if __name__ == "__main__":
    main()
