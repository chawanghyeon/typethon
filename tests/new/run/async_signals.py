import asyncio
import os
import signal


async def job(name: str, stop: asyncio.Event, done: asyncio.Queue[str]) -> None:
    turns = 0
    while not stop.is_set():
        turns += 1
        await asyncio.sleep(0)
    await done.put(f"{name} ran {turns > 0}")


def announce(name: str, stop: asyncio.Event) -> None:
    print("stopping", name)
    stop.set()


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    writer.write(await reader.readline())
    writer.close()


async def called_later() -> None:
    loop = asyncio.get_running_loop()
    done: asyncio.Queue[str] = asyncio.Queue()
    loop.call_later(0.02, done.put_nowait, "late")
    loop.call_soon(done.put_nowait, "soon")
    handle = loop.call_later(0.01, print, "never")
    handle.cancel()
    print(await done.get(), await done.get(), handle.cancelled())


async def main() -> None:
    await called_later()
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    reload = asyncio.Event()
    done: asyncio.Queue[str] = asyncio.Queue()
    commands: asyncio.Queue[int] = asyncio.Queue()
    loop.add_signal_handler(signal.SIGHUP, reload.set)
    loop.add_signal_handler(signal.SIGTERM, announce, "server", stop)
    for number in (signal.SIGUSR1, signal.SIGUSR2):
        loop.add_signal_handler(number, commands.put_nowait, number)
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    first = loop.create_task(job("first", stop, done))
    second = asyncio.create_task(job("second", stop, done))
    os.kill(os.getpid(), signal.SIGHUP)
    await reload.wait()
    print("reloaded")
    os.kill(os.getpid(), signal.SIGUSR2)
    print(await commands.get() == signal.SIGUSR2)
    signal.raise_signal(signal.SIGUSR1)
    print(await commands.get() == signal.SIGUSR1)
    print(loop.remove_signal_handler(signal.SIGHUP), loop.remove_signal_handler(signal.SIGHUP))
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    os.kill(os.getpid(), signal.SIGHUP)
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"last request\n")
    os.kill(os.getpid(), signal.SIGTERM)
    await stop.wait()
    print(await reader.readline())
    server.close()
    writer.close()
    await writer.wait_closed()
    await first
    await second
    print(sorted([await done.get(), await done.get()]))
    try:
        loop.add_signal_handler(signal.SIGKILL, stop.set)
    except RuntimeError as e:
        print(e)
    try:
        loop.add_signal_handler(1000, stop.set)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
