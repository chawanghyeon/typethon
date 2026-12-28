import socket
from http.client import HTTPConnection, HTTPResponse, ResponseNotReady

from typethon import inout

EMPTY = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
HELLO = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"


def second(conn: inout[HTTPConnection]) -> None:
    try:
        answer = conn.getresponse()
        print(answer.status, answer.read())
    except ResponseNotReady as e:
        print(type(e).__name__, e)


def dropped_unread() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("GET", "/first")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(HELLO)
            print(conn.getresponse().status)
            conn.request("GET", "/second")
            peer.recv(65536)
            peer.sendall(HELLO)
            second(conn)
        conn.close()


def line_of_a_head() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("HEAD", "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(EMPTY)
            first = conn.getresponse()
            print(first.status, first.readline())
            conn.request("GET", "/")
            peer.recv(65536)
            peer.sendall(EMPTY)
            second(conn)
            print(first.read())
            second(conn)
        conn.close()


def answered(server: socket.socket) -> HTTPResponse:
    conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
    conn.request("GET", "/")
    peer, _ = server.accept()
    with peer:
        peer.recv(65536)
        peer.sendall(HELLO)
    return conn.getresponse()


def main() -> None:
    dropped_unread()
    line_of_a_head()
    with socket.create_server(("127.0.0.1", 0)) as server:
        answer = answered(server)
        print(answer.read(2), answer.closed, answer.read(), answer.closed)


if __name__ == "__main__":
    main()
