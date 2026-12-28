import os
import sys

import httpx2

URL = sys.argv[1]
DECODED = ["/members", "/members/spoiled", "/members/cut", "/packed/5", "/packed/6", "/cut"]


def sends() -> None:
    with httpx2.Client(base_url=URL) as client:
        print(client.headers["User-Agent"])
        print(client.query("/echo", json={"a": 1}).text)
        print(client.post("/a/b?next=/x/y", follow_redirects=True).json()["method"])
        print(client.query("/a/b?next=/x/y", follow_redirects=True).json()["method"])
    print(httpx2.query(URL + "/echo", content="x").json()["body"])


def decodes() -> None:
    for path in DECODED:
        try:
            print(path, httpx2.get(URL + path).text)
        except httpx2.DecodingError as e:
            print(path, "refused", e)


def limits() -> None:
    r = httpx2.get(URL + "/hello")
    print(list(r.iter_lines()), list(r.iter_lines(max_line_length=None)))
    try:
        print(list(r.iter_lines(max_line_length=4)))
    except httpx2.DecodingError as e:
        print(e)
    try:
        print(httpx2.Timeout(connect=1.0))
    except ValueError as e:
        print(e)
    try:
        print(httpx2.get(URL + "/hello", headers={"X-One": "\xe9"}).text)
    except UnicodeEncodeError as e:
        print(e)


def proxies() -> None:
    os.environ["http_proxy"] = "http://127.0.0.1:1"
    for passed in ["127.0.0.0/8", "http://127.0.0.1", "10.0.0.0/8, [::1]", ".0.0.1", "*"]:
        os.environ["no_proxy"] = passed
        try:
            print(passed, httpx2.get(URL + "/hello").text)
        except httpx2.ConnectError:
            print(passed, "through the proxy")


def main() -> None:
    sends()
    decodes()
    limits()
    proxies()


if __name__ == "__main__":
    main()
