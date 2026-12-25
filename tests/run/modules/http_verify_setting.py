import ssl

import httpx
import requests

URL = "gopher://127.0.0.1/"


def context(checks: bool) -> ssl.SSLContext:
    made = ssl.create_default_context()
    if not checks:
        made.check_hostname = False
        made.verify_mode = ssl.CERT_NONE
    return made


def fetched(url: str, verify: bool) -> str:
    try:
        return httpx.get(url, verify=verify).text
    except httpx.UnsupportedProtocol as error:
        return str(error)


def shown(client: httpx.Client) -> None:
    try:
        print(client.get(URL).text)
    except httpx.UnsupportedProtocol as error:
        print(error)


def main() -> None:
    print(fetched(URL, True), fetched(URL, False))
    with httpx.Client(verify=context(False), timeout=1) as client:
        shown(client)
    with httpx.Client(verify=False) as client:
        shown(client)
    try:
        httpx.get(URL, verify=context(True))
    except httpx.UnsupportedProtocol as error:
        print(error)
    with requests.Session() as session:
        session.verify = False
        print(session.verify)


if __name__ == "__main__":
    main()
