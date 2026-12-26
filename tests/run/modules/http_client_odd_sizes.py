import socket
from http.client import HTTPConnection, HTTPException


def asked(answer: bytes, by_line: bool) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("GET", "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(answer)
        try:
            response = conn.getresponse()
            print(response.status, response.readline() if by_line else response.read())
        except HTTPException as e:
            print(type(e).__name__)
        except ValueError as e:
            print(e)
        conn.close()


def main() -> None:
    chunked = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
    for size in (b"5", b"-5", b"-1", b"fffffffffffffffffff", b"7fffffffffffffff", b"x", b""):
        asked(chunked + size + b"\r\nhello\r\n0\r\n\r\n", False)
    asked(chunked + b"3\r\na\nb\r\n0\r\n\r\n", True)
    asked(b"HTTP/1.1 99999999999999999999 OK\r\n\r\n", False)
    for length in (b"5", b"-5", b"99999999999999999999", b"x"):
        asked(b"HTTP/1.1 200 OK\r\nContent-Length: " + length + b"\r\n\r\nhello", False)


if __name__ == "__main__":
    main()
