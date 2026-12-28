import socket
from urllib.error import URLError
from urllib.request import Request, urlopen

from typethon import inout


def sent(request: inout[Request], data: bytes | None, start: str) -> list[str]:
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(1.0)
        request.full_url = f"http://127.0.0.1:{server.getsockname()[1]}/x"
        try:
            urlopen(request, data, timeout=0.3).close()
        except (URLError, TimeoutError) as e:
            print(type(e).__name__)
        peer, _ = server.accept()
        with peer:
            peer.settimeout(0.5)
            head = peer.recv(65536).decode("latin-1").partition("\r\n\r\n")[0]
    return [line for line in head.split("\r\n") if line.startswith(start)]


def main() -> None:
    request = Request("http://a.test/x", data=b"ab", headers={"Content-Length": "2", "X-Kept": "1"})
    print(request.header_items(), request.get_method())
    request.data = b"ab"
    print(request.has_header("Content-length"))
    request.data = b"abcd"
    print(request.header_items(), request.data)
    request.add_unredirected_header("Content-Length", "4")
    request.data = None
    print(request.header_items(), request.get_method())
    asked = Request("http://a.test/x", data=b"ab", headers={"Content-Length": "2"})
    print(sent(asked, b"abcdef", "Content-Length"))


if __name__ == "__main__":
    main()
