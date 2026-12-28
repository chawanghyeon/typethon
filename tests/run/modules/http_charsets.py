import asyncio
import socket
from email.message import Message
from http.client import HTTPConnection

import httpx

KINDS: tuple[str, ...] = (
    'text/html; title="a;charset=x"; charset=UTF-8',
    'text/html; note="a;b"; charset="latin-1"',
    'text/html; note="a\\";charset=x"; charset=ascii',
    "text/html; charset*=utf-8''koi8-r",
    "text/html; charset*=''iso-8859%2D1",
    "text/html; charset*=latin-1",
    "text/html; Charset = Latin-1 ; b=c",
    "text/html; charset=",
    "text/html",
)


def kept(kind: str) -> str | None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("GET", "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nContent-Length: 0\r\n\r\n".encode())
        response = conn.getresponse()
        found = response.headers.get_content_charset()
        response.read()
        conn.close()
        return found


def mailed(kind: str) -> str | None:
    message = Message()
    message["Content-Type"] = kind
    return message.get_param("title") if "title" in kind else message.get_content_type()  # type: ignore


async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    at = int((await reader.readline()).split()[1].decode().strip("/"))
    while await reader.readline() not in (b"\r\n", b""):
        pass
    head = f"HTTP/1.1 200 OK\r\nContent-Type: {KINDS[at]}\r\nContent-Length: 1\r\nConnection: close\r\n\r\n"
    writer.write(head.encode())
    writer.write(b"a")
    await writer.drain()
    writer.close()


async def ask() -> None:
    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    base = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    async with httpx.AsyncClient(trust_env=False) as client:
        for at in (0, 1, 2, 4, 5, 6, 7, 8):
            r = await client.get(f"{base}/{at}")
            print(at, r.encoding, r.text)
    server.close()


def main() -> None:
    for kind in KINDS:
        print(kind, repr(kept(kind)), mailed(kind))
    asyncio.run(ask())


if __name__ == "__main__":
    main()
