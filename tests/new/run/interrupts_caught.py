import asyncio
import signal
import subprocess
import time
from contextlib import suppress


class Lamp:
    def __enter__(self) -> None:
        print("on")

    def __exit__(self, *args: object) -> None:
        print("off")


def counted() -> int:
    n = 0
    while True:
        n += 1
        if n == 1000:
            signal.raise_signal(signal.SIGINT)


def stopped_outside(command: list[str]) -> None:
    with Lamp():
        subprocess.run(command, check=False)


async def worker() -> None:
    try:
        await asyncio.sleep(60)
    finally:
        print("worker ends")


async def served() -> None:
    other = asyncio.create_task(worker())
    await asyncio.sleep(0)
    signal.raise_signal(signal.SIGINT)
    print("goes on to the next wait")
    try:
        await asyncio.sleep(60)
    except asyncio.CancelledError:
        print("cancelled", other.done())
        raise


def main() -> None:
    try:
        print(counted())
    except KeyboardInterrupt as error:
        print("counted", repr(error))
    try:
        stopped_outside(["/bin/sh", "-c", "kill -INT $PPID; sleep 20"])
    except KeyboardInterrupt:
        print("run stopped")
    with suppress(KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)
        print("not here")
    try:
        asyncio.run(served())
    except KeyboardInterrupt:
        print("served")
    start = time.monotonic()
    time.sleep(0.01)
    print(time.monotonic() - start >= 0.01)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.raise_signal(signal.SIGINT)
    print("ignored")


if __name__ == "__main__":
    main()
