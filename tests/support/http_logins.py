import asyncio
import sys

import httpx
import requests
from requests.auth import AuthBase, HTTPBasicAuth, HTTPDigestAuth, HTTPProxyAuth

URL = sys.argv[1]
KINDS = ["MD5", "MD5-SESS", "SHA", "SHA-256", "SHA-512"]
PART = "Content-Disposition"


class TokenAuth(AuthBase):
    def __init__(self, token: str) -> None:
        self.token: str = token

    def __call__(self, r: requests.PreparedRequest) -> requests.PreparedRequest:
        r.headers["X-Token"] = f"{self.token} {r.method} {r.url.partition('/auth')[2]}"  # type: ignore
        return r


class LoudDigest(HTTPDigestAuth):
    def build_digest_header(self, method: str, url: str) -> str | None:
        print("build", method, url.partition("/digest")[2])
        self._thread_local.last_nonce = ""
        self._thread_local.nonce_count += 4
        return super().build_digest_header(method, url)


def logins() -> None:
    print(requests.get(URL + "/auth/token", auth=HTTPBasicAuth("me", "caf\xe9")).text)
    print(requests.get(URL + "/auth/token", auth=("me", "pw")).text)
    print(requests.get(URL + "/auth/token", auth=HTTPProxyAuth("me", "pw")).text)
    print(requests.get(URL + "/auth/move", auth=HTTPProxyAuth("me", "pw")).text)
    print(requests.get(URL + "/auth/token", auth=TokenAuth("t")).text)
    with requests.Session() as s:
        s.auth = TokenAuth("held")
        print(s.get(URL + "/auth/token").text, s.post(URL + "/auth/token", data={"k": "v"}).text)
        print(s.get(URL + "/auth/token", auth=("me", "pw")).text)
        s.auth = ("a", "b")
        print(s.get(URL + "/auth/token").text)
        s.auth = None
        print(s.get(URL + "/auth/token").text)


def digests() -> None:
    for kind in KINDS:
        for qop in ["auth", "none"]:
            r = requests.get(f"{URL}/digest/{kind}/{qop}/a?b=c", auth=HTTPDigestAuth("me", "pw"))
            print(kind, qop, r.status_code, r.text)
    wrong = requests.get(URL + "/digest/MD5/auth/a", auth=HTTPDigestAuth("me", "no"))
    print(wrong.status_code, wrong.text)
    print(requests.get(URL + "/digest/hop", auth=HTTPDigestAuth("me", "pw")).text)
    print(requests.get(URL + "/digest/hop", auth=HTTPDigestAuth("me", "pw"), allow_redirects=False).status_code)
    print(requests.get(URL + "/digest/MD5/auth/loud", auth=LoudDigest("me", "pw")).text)
    print(requests.get(URL + "/digest/MD5/auth/a", auth=HTTPDigestAuth("me", "pw"), cookies={"a": "b"}).text)
    with requests.Session() as s:
        s.auth = HTTPDigestAuth("me", "pw")
        for path in ["one", "two"]:
            print(s.get(f"{URL}/digest/SHA-256/auth/{path}").text)
        print(s.post(URL + "/digest/SHA-256/auth/three", data={"k": "v"}).text)
        print(s.get(URL + "/digest/hop").text)


def nameless() -> None:
    held: dict[str, tuple[str | None, bytes | str]] = {"a": (None, "text"), "b": ("b.txt", b"bytes")}
    for body in [requests.post(URL + "/parts", files=held).text, httpx.post(URL + "/parts", files=held).text]:
        print([line for line in body.split("\\r\\n") if PART in line or line in ("text", "bytes")])


async def modern() -> None:
    login = httpx.DigestAuth("me", "pw")
    for kind in ["MD5", "MD5-SESS", "SHA-SESS", "SHA-256", "SHA-512-SESS"]:
        print(kind, httpx.get(f"{URL}/digest/{kind}/auth/a?b=c", auth=httpx.DigestAuth("me", "pw")).text)
    with httpx.Client(auth=login) as client:
        for path in ["one", "two"]:
            print(client.get(f"{URL}/digest/MD5/auth/{path}").text)
        print(client.post(URL + "/digest/MD5/auth/three", data={"k": "v"}).text)
        print(client.get(URL + "/auth/token", auth=("x", "y")).text)
    async with httpx.AsyncClient(auth=httpx.DigestAuth(username="me", password="pw")) as peer:
        r = await peer.get(URL + "/digest/SHA-256/none/a")
        print(r.status_code, r.text)
    wrong = httpx.get(URL + "/digest/MD5/auth/a", auth=httpx.DigestAuth("me", "no"))
    print(wrong.status_code, wrong.text)


async def main() -> None:
    logins()
    digests()
    nameless()
    await modern()


if __name__ == "__main__":
    asyncio.run(main())
