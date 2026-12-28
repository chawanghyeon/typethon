import asyncio

import httpx
import requests


def of_a_client() -> None:
    with httpx.Client(headers={"X-Mine": "1", "X-mine-Too": "2"}) as client:
        for name in ("User-Agent", "Accept", "Accept-Encoding", "Connection"):
            del client.headers[name]
        client.headers["X-MINE"] = "3"
        print([name for name in client.headers], list(client.headers.items()), list(client.headers.values()))
        client.headers.update({"x-Mine": "4", "Authorization": "Bearer t"})
        print(client.headers, len(client.headers), client.headers["authorization"], "X-mine" in client.headers)
        for step in ("read", "delete"):
            try:
                if step == "read":
                    print(client.headers["X-None"])
                else:
                    del client.headers["X-None"]
            except KeyError as e:
                print(repr(e))


def of_a_session() -> None:
    with requests.Session() as session:
        session.headers.clear()
        session.headers.update({"X-Mine": "1", "Authorization": "t"})
        session.headers.update({"X-MINE": "2"})
        print(session.headers, list(session.headers.keys()))


async def twice(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while await reader.readline() not in (b"\r\n", b""):
        pass
    writer.write(b"HTTP/1.1 200 OK\r\nX-Two: a\r\nX-Two: b\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    await writer.drain()
    writer.close()


async def of_an_answer() -> None:
    server = await asyncio.start_server(twice, "127.0.0.1", 0)
    async with httpx.AsyncClient(trust_env=False) as client:
        r = await client.get(f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/")
        print(r.headers, len(r.headers), list(r.headers), r.headers["X-Two"])
    server.close()


def main() -> None:
    of_a_client()
    of_a_session()
    asyncio.run(of_an_answer())


if __name__ == "__main__":
    main()
