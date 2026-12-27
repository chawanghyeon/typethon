import asyncio
import sys


async def waits() -> int:
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(2, print, "stopped")
    await asyncio.sleep(0)
    return 1


async def reads() -> bytes:
    reader = asyncio.StreamReader()
    loop = asyncio.get_running_loop()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
    return await reader.read()


def total() -> int:
    return asyncio.run(waits())


def given() -> bytes:
    return asyncio.run(reads())
