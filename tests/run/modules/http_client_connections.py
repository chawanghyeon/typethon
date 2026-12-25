import http.client
import socket
from http.client import HTTPConnection, HTTPException


def whole(peer: socket.socket) -> bytes:
    data = b""
    while b"\r\n\r\n" not in data:
        data += peer.recv(65536)
    head, _, body = data.partition(b"\r\n\r\n")
    sizes = [int(line.split(b":")[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length:")]
    while len(body) < sum(sizes):
        body += peer.recv(65536)
    return head + b"\r\n\r\n" + body


def heard(peer: socket.socket, port: int) -> None:
    text = whole(peer).decode("latin-1").replace(str(port), "PORT")
    for line in text.split("\r\n"):
        print("  >", line)


def asked(answers: list[bytes], method: str, body: str | bytes | None, headers: dict[str, str]) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(method, "/a?b=1", body, headers)
        peer, _ = server.accept()
        with peer:
            heard(peer, port)
            for answer in answers:
                peer.sendall(answer)
        try:
            response = conn.getresponse()
            print(response.status, response.reason, response.getheaders())
            print(response.getheader("content-type", "none"), response.read(3), response.read())
        except http.client.IncompleteRead as e:
            print(repr(e), e.partial, e.expected)
        except HTTPException as e:
            print(type(e).__name__, e)
        conn.close()


def kept() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        conn = http.client.HTTPConnection(f"127.0.0.1:{port}")
        print(conn.host, conn.port == port)
        conn.request("GET", "/first")
        peer, _ = server.accept()
        with peer:
            for name in ("first", "second"):
                whole(peer)
                peer.sendall(f"HTTP/1.1 200 OK\r\nContent-Length: {len(name)}\r\n\r\n{name}".encode())
                print(conn.getresponse().read())
                if name == "first":
                    conn.request("POST", "/second", body=b"data")
        conn.close()


def misused() -> None:
    conn = HTTPConnection("127.0.0.1", 9)
    try:
        conn.getresponse()
    except http.client.ResponseNotReady as e:
        print(type(e).__name__, e)
    try:
        conn.request("GET", "/a b")
    except http.client.InvalidURL as e:
        print(e)
    try:
        conn.request("GET", "/")
    except http.client.CannotSendRequest as e:
        print(type(e).__name__, e)
    try:
        HTTPConnection("host:port")
    except http.client.InvalidURL as e:
        print(e)
    print(http.client.HTTPSConnection("example.com").port, HTTPConnection("[::1]").host)


def main() -> None:
    plain = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 11\r\n\r\nhello world"
    asked([plain], "GET", None, {})
    asked([plain], "POST", "name=ann", {"Content-Type": "application/x-www-form-urlencoded"})
    chunks = b"5\r\nhello\r\n6;x=y\r\n world\r\n0\r\nT: 1\r\n\r\n"
    asked([b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n", chunks], "GET", None, {"Accept": "*/*"})
    asked([b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.0 404 Not Found\r\n\r\nto the end"], "PUT", b"x", {})
    asked([b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\ntoo short"], "GET", None, {})
    asked([b"nonsense\r\n\r\n"], "GET", None, {})
    asked([], "GET", None, {})
    kept()
    misused()


if __name__ == "__main__":
    main()
