from __future__ import annotations

import asyncio

from typethon import inout, own


class Tail:
    def __init__(self) -> None:
        self.data: bytes = b""


async def collect(stream: own[list[bytes]], tail: Tail) -> None:
    for x in stream:
        await asyncio.sleep(0)
        tail.data = tail.data + x


async def finish() -> bytes:
    tail = Tail()
    reader = asyncio.create_task(collect([b"a", b"b"], tail))
    try:
        await asyncio.sleep(0)
        await reader
    finally:
        reader.cancel()
    return tail.data
