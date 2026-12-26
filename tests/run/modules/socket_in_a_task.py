import asyncio
import http.client
import socket


async def ask(server: socket.socket) -> bytes:
    with socket.create_connection(server.getsockname()) as near:
        far, _ = server.accept()
        near.sendall(b"hello")
        await asyncio.sleep(0)
        far.sendall(far.recv(10).upper())
        far.close()
        return near.recv(10)


async def fetch(server: socket.socket) -> bytes:
    host, port = server.getsockname()
    conn = http.client.HTTPConnection(host, port)
    conn.request("GET", "/")
    far, _ = server.accept()
    print(far.recv(5))
    far.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
    return conn.getresponse().read()


def main() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        print(asyncio.run(ask(server)), asyncio.run(fetch(server)))


if __name__ == "__main__":
    main()
