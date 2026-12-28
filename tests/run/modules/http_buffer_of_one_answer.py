import socket
from http.client import HTTPConnection, HTTPResponse
from http.server import BaseHTTPRequestHandler, HTTPServer


def head_with_a_body() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request("HEAD", "/first")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nwrong")
            first = conn.getresponse()
            print(first.status, first.read())
            conn.request("GET", "/second")
            peer.recv(65536)
            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nright")
            second = conn.getresponse()
            print(second.status, second.read())
        conn.close()


def tried(response: HTTPResponse, size: int) -> None:
    try:
        print(response.read(size))
    except TimeoutError as e:
        print("late:", e)
    except OSError as e:
        print("spoiled:", e)


def after_a_timeout() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=0.3)
        conn.request("GET", "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\nabc")
            response = conn.getresponse()
            tried(response, 6)
            peer.sendall(b"def")
            tried(response, 6)
        conn.close()


class Slow(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        self.connection.settimeout(0.3)
        for _ in range(2):
            try:
                print(self.rfile.read(6))
            except TimeoutError as e:
                print("late:", e)
            except OSError as e:
                print("spoiled:", e)


def in_a_server() -> None:
    with HTTPServer(("127.0.0.1", 0), Slow) as server:
        client = socket.create_connection(("127.0.0.1", server.server_port))
        client.sendall(b"POST / HTTP/1.0\r\nContent-Length: 6\r\n\r\nabc")
        server.handle_request()
        client.close()


def main() -> None:
    head_with_a_body()
    after_a_timeout()
    in_a_server()


if __name__ == "__main__":
    main()
