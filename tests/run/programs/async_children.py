import asyncio
import signal


async def lines_of(command: str) -> int:
    process = await asyncio.create_subprocess_shell(
        command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    output = process.stdout
    assert output is not None
    async for line in output:
        print(line.decode().rstrip())
    return await process.wait()


async def main() -> None:
    process = await asyncio.create_subprocess_exec(
        "tr", "a-z", "A-Z", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
    )
    print(process.returncode, process.pid > 0)
    out, _ = await process.communicate(b"some text\n" * 20000)
    print(len(out), out[:10], process.returncode)
    print(await lines_of("echo one; echo two >&2; exit 3"))
    command = ["sh", "-c", 'echo "$NAME in $(pwd)"; echo problem >&2']
    child = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd="/",
        env={"NAME": "child", "PATH": "/usr/bin:/bin"},
        start_new_session=True,
    )
    print(await child.communicate(), child.returncode)
    sleeper = await asyncio.create_subprocess_exec("sleep", "60")
    try:
        await asyncio.wait_for(sleeper.wait(), 0.05)
    except TimeoutError:
        print("still running", sleeper.returncode)
    sleeper.terminate()
    print(await sleeper.wait() == -signal.SIGTERM)
    try:
        sleeper.kill()
    except ProcessLookupError:
        print("gone")
    try:
        await asyncio.create_subprocess_exec("no-such-program-here", "x")
    except FileNotFoundError as e:
        print(e)
    results = await asyncio.gather(*[lines_of(f"exit {n}") for n in range(4)])
    print(results)
    quiet = await asyncio.create_subprocess_exec("cat", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
    given, shown = quiet.stdin, quiet.stdout
    assert given is not None
    assert shown is not None
    for text in ("ping\n", "pong\n"):
        given.write(text.encode())
        await given.drain()
        print(await shown.readline())
    given.close()
    print(await shown.read(), await quiet.wait())


if __name__ == "__main__":
    asyncio.run(main())
