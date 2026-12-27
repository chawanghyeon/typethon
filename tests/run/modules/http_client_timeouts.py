import asyncio
import socket

import httpx
import requests


async def late(url: str) -> None:
    async with httpx.AsyncClient(timeout=0.2) as client:
        try:
            await client.get(url)
        except httpx.ReadTimeout as e:
            print("async", [str(e)])


def main() -> None:
    silent = socket.create_server(("127.0.0.1", 0))
    port = silent.getsockname()[1]
    url = f"http://127.0.0.1:{port}/a"
    try:
        requests.get(url, timeout=1)
    except requests.ReadTimeout as e:
        print(str(e).replace(str(port), "PORT"))
    try:
        requests.get(url, timeout=(1, 0.3))
    except requests.Timeout as e:
        print(str(e).replace(str(port), "PORT"))
    try:
        httpx.get(url, timeout=0.2)
    except httpx.ReadTimeout as e:
        print("sync", [str(e)])
    asyncio.run(late(url))
    silent.close()


if __name__ == "__main__":
    main()
