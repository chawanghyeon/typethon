import asyncio

import httpx
import requests


def chosen(login: httpx.BasicAuth | None) -> bool:
    return isinstance(login, httpx.BasicAuth)


def refused(error: requests.RequestException) -> bool:
    return isinstance(error, requests.exceptions.SSLError)


async def opened() -> None:
    reader, writer = await asyncio.open_connection("example.org", 443, ssl=True)
    print(await reader.readline())
    writer.close()


def main() -> None:
    module = httpx
    print(module, chosen(None), refused(requests.RequestException("x")))
    print(httpx.MockTransport(None))
    asyncio.run(opened())


if __name__ == "__main__":
    main()
