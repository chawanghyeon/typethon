import urllib.request

import httpx
import requests

U = "http://127.0.0.1:9/"


def ask(kind: int, v: str) -> None:
    if kind == 0:
        requests.get(U, headers={"X-A": v})
    if kind == 1:
        requests.get(U, cookies={"a": v})
    if kind == 2:
        requests.get(U, headers={v: "a"})
    if kind == 3:
        httpx.get(U, headers={"X-A": v})
    if kind == 4:
        httpx.get(U, headers={v: "a"})
    if kind == 5:
        httpx.get(U, cookies={"a": v})
    if kind == 6:
        urllib.request.urlopen(urllib.request.Request(U, headers={"X-A": v}))
    if kind == 7:
        urllib.request.urlopen(urllib.request.Request(U, headers={v: "a"}))


def main() -> None:
    for v in ["내", "é"]:
        for i in range(8):
            try:
                ask(i, v)
            except UnicodeEncodeError as e:
                print(v, i, e)
            except Exception:
                print(v, i, "other")


if __name__ == "__main__":
    main()
