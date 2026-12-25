import asyncio
import os
import sys
import urllib.request

import httpx
import requests

OPEN = f"http://127.0.0.1:{sys.argv[1]}"
KNOWN = f"http://me:p%40w@127.0.0.1:{sys.argv[1]}"
SAFE = f"https://127.0.0.1:{sys.argv[2]}/safe"


def by_requests() -> None:
    both = {"http": KNOWN, "https": KNOWN}
    print(requests.get("http://example.test/a?b=1", proxies={"http": OPEN}).text)
    print(requests.post("http://example.test:81/a", proxies=both, data="x").text)
    print(requests.get(SAFE, proxies=both, verify=False).text)
    try:
        requests.get(SAFE, proxies={"https": OPEN}, verify=False)
    except requests.exceptions.ProxyError as e:
        print("refused", "407 Proxy Authentication Required" in str(e))
    with requests.Session() as s:
        s.proxies = both
        print(s.get("http://example.test/s").text, s.get(SAFE, verify=False).text)
        s.proxies.update({"http": OPEN})
        print(s.get("http://example.test/s").text)
    os.environ["http_proxy"] = OPEN.removeprefix("http://")
    print(requests.get("http://example.test/env").text, urllib.request.urlopen("http://example.test/u").read())
    os.environ["no_proxy"] = "127.0.0.1, .test"
    try:
        requests.get("http://example.test/env")
    except requests.exceptions.ConnectionError:
        print("no proxy")
    del os.environ["http_proxy"]
    del os.environ["no_proxy"]
    with requests.Session() as s:
        s.trust_env = False
        s.headers = {"X-One": "1"}  # type: ignore
        print(s.trust_env, s.headers["X-One"])


def by_httpx() -> None:
    print(httpx.get("http://example.test/a", proxy=KNOWN).text)
    with httpx.Client(proxy=KNOWN, verify=False) as c:
        print(c.get(SAFE).text, c.get("http://example.test/b").text)
    try:
        httpx.get(SAFE, proxy=OPEN, verify=False)
    except httpx.ProxyError as e:
        print("refused", e)


async def waited() -> None:
    async with httpx.AsyncClient(proxy=KNOWN, verify=False) as c:
        a, b = await c.get(SAFE), await c.get("http://example.test/c")
        print(a.text, b.text)


def main() -> None:
    by_requests()
    by_httpx()
    asyncio.run(waited())


if __name__ == "__main__":
    main()
