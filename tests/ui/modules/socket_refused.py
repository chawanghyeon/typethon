import asyncio
import http.client
import socket
import ssl


def secured(sock: ssl.SSLSocket) -> None:
    print(ssl.wrap_socket)


async def ask(host: str) -> bytes:
    with socket.create_connection((host, 80)) as sock:
        sock.sendall(b"hello")
        return sock.recv(10)


async def fetch(host: str) -> int:
    conn = http.client.HTTPConnection(host)
    conn.request("GET", "/")
    return conn.getresponse().status


def main() -> None:
    print(asyncio.run(ask("localhost")), asyncio.run(fetch("localhost")))
    print(socket.getaddrinfo("localhost", 80))


if __name__ == "__main__":
    main()
