import http.client
import socket


def served(answer: bytes, method: str = "GET", body: str | bytes | None = None) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        connection = http.client.HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        connection.request(method, "/x?y=1", body, {"X-A": "1", "Host": "h"})
        peer, _ = server.accept()
        got = peer.recv(65536)
        size = 4 if b"Length: 4" in got else 2 if b"Length: 2" in got else 0
        while len(got.partition(b"\r\n\r\n")[2]) < size:
            got += peer.recv(65536)
        print(got)
        peer.sendall(answer)
        peer.close()
        try:
            response = connection.getresponse()
            print(response.status, response.reason, response.version, response.getheaders())
            print(response.getheader("X-Two"), response.getheader("none", "-"), response.length)
            print(response.read(2), response.read(), response.isclosed(), response.read())
        except http.client.HTTPException as error:
            print(type(error).__name__, error)
        connection.close()


def main() -> None:
    served(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nX-Two: a\r\nX-Two: b\r\n\r\nhello")
    served(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2;x=y\r\nde\r\n0\r\nT: 1\r\n\r\n")
    served(b"HTTP/1.0 404 Not Found\r\n\r\nto the end")
    served(b"HTTP/1.1 204 No Content\r\n\r\n", "DELETE")
    served(b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\n", "HEAD")
    served(b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\nshort")
    served(b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 201 Created\r\nContent-Length: 0\r\n\r\n", "POST", "text")
    served(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok", "PUT", b"\x00\xff")
    served(b"nonsense\r\n\r\n")
    served(b"")
    served(b"HTTP/1.1 200 OK\r\n" + b"A: b\r\n" * 200 + b"\r\n")
    for host in ("a b", "host:x", "h:80", "[::1]:81", "::1"):
        try:
            made = http.client.HTTPConnection(host)
            print(made.host, made.port)
        except http.client.InvalidURL as error:
            print("InvalidURL", error)
    connection = http.client.HTTPConnection("127.0.0.1", 1)
    try:
        connection.getresponse()
    except http.client.ResponseNotReady as error:
        print("not ready", error)
    try:
        connection.putheader("A", "b")
    except http.client.CannotSendHeader as error:
        print("no header", repr(error))
    print(http.client.responses[404])


if __name__ == "__main__":
    main()
