import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

import httpx
import requests
from requests import codes
from requests.auth import HTTPBasicAuth
from requests.exceptions import ConnectionError, HTTPError, RequestException, Timeout

URL = sys.argv[1]


def fetch(url: str, token: str | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(url, headers=headers, params=params, timeout=(3, 5))
    r.raise_for_status()
    data: dict[str, Any] = r.json()
    return data


def sessions() -> None:
    with requests.Session() as s:
        s.auth = ("me", "pw")
        s.params = {"key": "k1", "n": 1}
        s.headers.update({"X-Mine": "me"})
        print(s.get(URL + "/auth/seen").text.partition(" | ")[2], s.auth)
        s.auth = None
        print(s.get(URL + "/x", params={"n": 2, "z": "a b"}).json()["path"])
        print(s.headers["x-mine"], "X-MINE" in s.headers, s.headers.get("nope"), s.headers.pop("X-Mine"))
        print("x-mine" in s.headers, s.max_redirects, s.verify)
        s.verify = False
        s.cookies.set("d", "1", domain="127.0.0.1")
        s.cookies.update({"e": "2"})
        r = s.post(URL + "/login")
        print(r.cookies.get("session"), r.cookies.get_dict(), "nope" in r.cookies, len(r.cookies))
        print(sorted(f"{c.name}={c.value}" for c in s.cookies), s.cookies.get("e", "none"), s.cookies["e"])
        s.cookies.clear()
        print(s.cookies.get("e"), len(s.cookies), s.verify)
        s.max_redirects = 3
        try:
            s.get(URL + "/loop")
        except requests.TooManyRedirects as e:
            print(e)


def sent() -> None:
    print(requests.post(URL + "/a", data=json.dumps({"a": 1}), headers={"Content-Type": "application/json"}).json())
    print(requests.put(URL + "/a", data=b"raw").json(), requests.delete(URL + "/a", json={"x": [1]}).json()["body"])
    print(requests.post(URL + "/a", data={"a": 1, "b": [1, "x"], "c": None, "d": True}).json()["body"])
    print(requests.post(URL + "/a", {"a": "1"}, {"ignored": 1}).json()["body"])
    print(requests.post(URL + "/a", json={"k": None, "s": "é"}).json()["body"])
    print(requests.get(URL + "/a", {"q": ["x", "y"]}).json()["path"], requests.get(URL + "/a", "q=1").json()["path"])
    r = requests.post(URL + "/up", data={"note": "hi"}, files={"file": ("a.txt", b"one\ntwo")})
    echoed: dict[str, str] = r.json()
    boundary = echoed["type"].partition("boundary=")[2]
    print(len(boundary), echoed["type"].replace(boundary, "B"), repr(echoed["body"].replace(boundary, "B")))
    print(requests.get(URL + "/auth/seen", auth=HTTPBasicAuth("a", "b")).text.partition(" | ")[2])
    print(requests.head(URL + "/hello").status_code)
    print(requests.request("GET", URL + "/hello", params=None, data=None).text)


def read() -> None:
    with requests.get(URL + "/hello", stream=True) as r:
        for chunk in r.iter_content(chunk_size=2):
            print(chunk)
    print([line for line in requests.get(URL + "/hello").iter_lines()])
    print([line.upper() for line in requests.get(URL + "/latin").iter_lines(decode_unicode=True)])
    print([line for line in requests.get(URL + "/hello").iter_lines(chunk_size=2)])
    moved = requests.get(URL + "/redirect")
    for answer in [*moved.history, moved]:
        print(answer.status_code, answer.is_redirect, answer.is_permanent_redirect, answer.links, len(answer.history))
    print(r.status_code == codes.ok, r.status_code == requests.codes.not_found, bool(r))


def failures() -> None:
    try:
        fetch(URL + "/missing", "t")
    except HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            print("missing", e.response.text, e)
    try:
        requests.get(URL + "/slow", timeout=0.2)
    except (Timeout, ConnectionError) as e:
        print(type(e).__name__)
    except RequestException:
        print("other")
    for kind in ("json", "schema"):
        try:
            if kind == "json":
                requests.get(URL + "/hello").json()
            else:
                requests.get("nowhere")
        except ValueError as e:
            print(type(e).__name__, e)
    try:
        requests.get(URL + "/hello").json()
    except json.JSONDecodeError:
        print("bad json")
    try:
        requests.get(URL + "/hello").json()
    except RequestException as e:
        print(type(e).__name__, isinstance(e, ValueError), isinstance(e, OSError))


def signed_in(login: httpx.BasicAuth | None) -> str:
    return httpx.get(URL + "/auth/seen", auth=login).text.partition(" | ")[2]


def others() -> None:
    print(signed_in(httpx.BasicAuth("a", "b")), signed_in(None))
    with requests.Session() as session:
        print(session.headers.setdefault("Accept", "text/plain"), session.headers.setdefault("X-Kept", "1"))
        session.headers.setdefault("X-Kept", "2")
        print(session.headers["x-kept"])
    with urllib.request.urlopen(URL + "/json") as opened:
        print(opened.code, opened.headers.get_content_charset(), opened.headers.get_content_type(), opened.read())
        print(opened.getheader("Content-Type"), opened.getheader("nope", "-"))
        given = dict(opened.headers)
        print(given["Content-Type"], [name.upper() for name in given if name.startswith("Content")])
    try:
        urllib.request.urlopen(URL + "/missing")
    except urllib.error.HTTPError as e:
        print(e.code, e.reason, e.read())
    path, headers = urllib.request.urlretrieve(URL + "/hello")
    with open(path, "rb") as saved:
        print(saved.read(), headers["X-Test"])
    kept, _ = urllib.request.urlretrieve(URL + "/json", path)
    with open(path, "rb") as saved:
        print(saved.read(), kept == path)
    os.unlink(path)
    with httpx.Client(auth=("u", "p"), params={"k": 1}, timeout=httpx.Timeout(5.0, connect=2.0)) as client:
        client.headers["X-Mine"] = "httpx"
        client.headers.update({"X-Other": "1"})
        print(client.get(URL + "/auth/seen").text.partition(" | ")[2])
        print(client.post(URL + "/x", params={"z": True}, data={"a": [1, 2], "b": None}).json())
        client.cookies.set("lang", "ko")
        print(client.get(URL + "/cookies").text, client.cookies.get("lang"))
        r = client.get(URL + "/enter")
        print(r.cookies.get("entered"), dict(client.cookies))
        with client.stream("GET", URL + "/hello") as answer:
            print([line for line in answer.iter_lines()])
        print(client.is_closed)
    print(client.is_closed, httpx.Client().is_closed)
    print(httpx.get(URL + "/auth/seen", auth=("x", "y")).text.partition(" | ")[2], httpx.Timeout(3.0))


def compressed() -> None:
    for path in ("/members", "/members/spoiled", "/members/cut", "/cut"):
        print(httpx.get(URL + path).content, requests.get(URL + path).content)


def main() -> None:
    steps: list[Callable[[], None]] = [sessions, sent, read, failures, others, compressed]
    for step in steps:
        step()


if __name__ == "__main__":
    main()
