import sys
import urllib.request

import httpx
import requests

URL = sys.argv[1]


def opened(method: str | None, headers: dict[str, str]) -> None:
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + "/hello", method=method, headers=headers)) as r:
            print(r.read())
    except (ValueError, OSError) as e:
        print(type(e).__name__, e)


def main() -> None:
    opened("GET / HTTP/1.1\r\nHost: a\r\n\r\nX", {})
    opened("GE\0T", {})
    for name in ("X\r\nY", "X:Y", " X", "", "X\n", "Xé"):
        opened(None, {name: "v"})
    for value in ("a\r\nb", "a\rb", "a\n", "é", "가"):
        opened(None, {"X-A": value})
    for name, value in (("a", "b\r\nX: 1"), ("a\r\nX", "b"), ("a", "b\nc"), ("a", "b\x01c"), ("a", "é")):
        with requests.Session() as session:
            session.cookies.set(name, value)
            print(repr(session.cookies.get(name)))
            try:
                print(session.get(URL + "/cookies").text)
            except (ValueError, OSError) as e:
                print(type(e).__name__, e)
        if not value.isascii():
            continue
        with httpx.Client() as client:
            try:
                client.cookies.set(name, value)
                print(repr(client.cookies.get(name)))
                print(client.get(URL + "/cookies").text)
            except (httpx.LocalProtocolError, UnicodeEncodeError) as e:
                print(type(e).__name__, e)


if __name__ == "__main__":
    main()
