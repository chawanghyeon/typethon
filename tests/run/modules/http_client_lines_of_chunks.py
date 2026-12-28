import socket
from http.client import HTTPConnection, HTTPException


def lines(body: bytes) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("GET", "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + body)
        response = conn.getresponse()
        try:
            print(response.readline())
            print(response.readline(), response.read())
        except HTTPException as e:
            print(type(e).__name__, e)
        conn.close()


def main() -> None:
    lines(b"4\r\na\nbc\r\n2\r\nd\n\r\n0\r\n\r\n")
    lines(b"x\r\nabc\r\n0\r\n\r\n")
    lines(b"4\r\na\nbc\r\nzz\r\nd\r\n0\r\n\r\n")
    lines(b"3\r\nabc\r\n")
    lines(b"3\r\nabc")
    lines(b"5\r\nabc")
    lines(b"")


if __name__ == "__main__":
    main()
