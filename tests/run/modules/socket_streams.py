import os
import socket
import tempfile
from typing import Self

from typethon import inout


class Link:
    def __init__(self) -> None:
        self.sock: socket.socket | None = None

    def open(self: inout[Self], port: int) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect(("127.0.0.1", port))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, True)
        self.sock = sock

    def say(self, text: str) -> None:
        if self.sock is not None:
            self.sock.sendall(text.encode())

    def close(self: inout[Self]) -> None:
        if self.sock is not None:
            self.sock.shutdown(socket.SHUT_RDWR)
            self.sock.close()
        self.sock = None


def read_all(sock: socket.socket) -> bytes:
    found = b""
    while True:
        part = sock.recv(4)
        if not part:
            return found
        found += part


def linked() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()
    link = Link()
    link.open(port)
    peer, address = server.accept()
    print(host, address[0], peer.gettimeout())
    link.say("hello there")
    print(peer.recv(5, socket.MSG_PEEK), peer.recv(5))
    link.close()
    print(read_all(peer), link.sock is None)
    peer.close()
    print(peer.fileno())
    server.close()


def served() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
            peer, address = server.accept()
            with peer:
                print(address == client.getsockname(), client.getpeername() == ("127.0.0.1", port))
                print(client.gettimeout(), client.send(b"abc"), peer.recv(10))
                peer.sendall(b"done")
            print(read_all(client))


def by_path() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "s")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(path)
            server.listen()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(path)
                print(client.connect_ex(path) != 0, client.send(b"over a path"))


def datagrams() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as first:
        first.bind(("127.0.0.1", 0))
        first.settimeout(5)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as second:
            second.bind(("127.0.0.1", 0))
            print(second.sendto(b"ping", first.getsockname()))
            data, sender = first.recvfrom(100)
            print(data, sender == second.getsockname())


def addresses() -> None:
    for family, kind, proto, name, address in socket.getaddrinfo(
        "127.0.0.1", 80, socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP
    ):
        print(family == socket.AF_INET, kind == socket.SOCK_STREAM, proto, repr(name), address)


def main() -> None:
    linked()
    served()
    by_path()
    datagrams()
    addresses()


if __name__ == "__main__":
    main()
