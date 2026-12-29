import asyncio


async def drained(writer: asyncio.StreamWriter) -> str:
    try:
        await writer.drain()
    except ConnectionError as error:
        return type(error).__name__
    return "drained"


async def after_the_end() -> None:
    child = await asyncio.create_subprocess_exec(
        "/bin/echo", "hi", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
    )
    given, shown = child.stdin, child.stdout
    assert given is not None
    assert shown is not None
    shown_text, code = await shown.read(), await child.wait()
    await asyncio.sleep(0.05)
    print(shown_text, code, given.is_closing())
    given.write(b"too late")
    print(await drained(given))
    await given.wait_closed()


async def with_bytes_left() -> None:
    child = await asyncio.create_subprocess_exec("sleep", "0.2", stdin=asyncio.subprocess.PIPE)
    given = child.stdin
    assert given is not None
    given.write(b"x" * 1000000)
    print(await drained(given), given.is_closing(), await child.wait())


async def while_it_runs() -> None:
    child = await asyncio.create_subprocess_exec("sh", "-c", "exec 0<&-; sleep 0.6", stdin=asyncio.subprocess.PIPE)
    given = child.stdin
    assert given is not None
    for _ in range(50):
        if given.is_closing():
            break
        await asyncio.sleep(0.01)
    print(given.is_closing(), child.returncode, await child.wait())


async def main() -> None:
    await after_the_end()
    await with_bytes_left()
    await while_it_runs()


if __name__ == "__main__":
    asyncio.run(main())
