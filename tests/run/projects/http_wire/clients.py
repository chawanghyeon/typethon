import socket

import httpx
import requests
from requests.auth import AuthBase
from wire import address, arrived, listener


class Token(AuthBase):
    def __init__(self, value: str) -> None:
        self.value: str = value

    def __call__(self, r: requests.PreparedRequest) -> requests.PreparedRequest:
        r.headers["X-Token"] = self.value
        return r


def asked(client: httpx.Client, start: str) -> None:
    server = listener()
    try:
        client.get(address(server))
    except httpx.ReadTimeout:
        print(arrived(server, start))
    except httpx.LocalProtocolError as e:
        print(type(e).__name__, e)
    server.close()


def of_httpx() -> None:
    for value in ("b\nc", "b\0c", "b\x01\x02c", "b ", "fine"):
        with httpx.Client(cookies={"a": value}, timeout=0.3, trust_env=False) as client:
            print(repr(client.cookies.get("a")))
            asked(client, "Cookie")
            client.cookies.clear()
            print(len(client.cookies))
            asked(client, "Cookie")
            client.cookies.set("s", value)
            client.cookies.update({"u": value})
            print([client.cookies.get(name) for name in ("s", "u")])
            asked(client, "Cookie")


def tried(start: str, cookies: dict[str, str], headers: dict[str, str], token: str = "t") -> None:
    server = listener()
    try:
        requests.get(address(server), cookies=cookies, headers=headers, auth=Token(token), timeout=0.3)
    except requests.exceptions.ReadTimeout:
        print([line.encode("latin-1") for line in arrived(server, start)])
    except ValueError as e:
        print(type(e).__name__, e)
    server.close()


def of_requests() -> None:
    for value in (" abc", "a\r\n b", "a\nb", "a\n\tb", "a\0b", "a\x01b\x02\x01n", "caf\u00e9"):
        tried("X-Token", {}, {}, value)
        tried("X-Mine", {}, {"X-Mine": value})
        tried("Cookie", {"a": value, "b": "c"}, {})


def before_connecting() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        url = address(probe)
    with requests.Session() as session:
        session.cookies.set("a", "b\nX: 1")
        print(repr(session.cookies.get("a")))
        for _ in range(2):
            try:
                session.get(url, timeout=0.3)
            except requests.exceptions.ConnectionError:
                print("ConnectionError")
            except ValueError as e:
                print(type(e).__name__, e)
            session.cookies.clear()


def clients() -> None:
    of_httpx()
    of_requests()
    before_connecting()
