import asyncio
from typing import Self

from typethon import inout


class Client:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.sent: list[str] = []

    async def __aenter__(self) -> "Client":
        print("in")
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("out")

    async def post(self: inout[Self], text: str) -> int:
        self.sent.append(text)
        return len(self.sent) + self.n


class Hook:
    def __init__(self) -> None:
        self.client: Client = Client(10)

    async def run(self: inout[Self]) -> None:
        async with self.client as client:
            print(await client.post("a"), await client.post("b"))
        print(self.client.sent)


async def main() -> None:
    hook = Hook()
    await hook.run()
    lock = asyncio.Lock()
    async with lock:
        print("locked")
    c = Client(3)
    async with c as d:
        print(await d.post("x"))
    print(c.sent)


if __name__ == "__main__":
    asyncio.run(main())
