import asyncio
import os
import subprocess
import tempfile


def fed_twice() -> None:
    p = subprocess.Popen(["sh", "-c", "sleep 1; cat > /dev/null"], stdin=subprocess.PIPE)
    try:
        p.communicate(b"x" * 1000000, timeout=0.2)
    except subprocess.TimeoutExpired as e:
        print("late", e.timeout)
    if p.stdin is not None:
        p.stdin.close()
    print("ended", p.wait(timeout=20.0))


async def said() -> int:
    child = await asyncio.create_subprocess_exec("echo", "to the screen")
    return await child.wait()


def after_a_refusal(path: str) -> None:
    with open(path, "w") as log:
        try:
            subprocess.run(["echo", "a\x00b"], check=False, stdout=log)
        except ValueError as e:
            print(e, flush=True)
        print(asyncio.run(said()))
    with open(path) as shown:
        print(repr(shown.read()))


def lowest() -> int:
    fd = os.open("/dev/null", os.O_RDONLY)
    os.close(fd)
    return fd


def closed_stream() -> None:
    fd = lowest()
    try:
        done = subprocess.run(["echo", "belongs nowhere"], check=False, stdout=fd)
        print("ran", done.returncode)
    except OSError as e:
        print(type(e).__name__, e.errno, e)


def refused_talk() -> None:
    p = subprocess.Popen(["echo", "hi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    before = lowest()
    for _ in range(3):
        try:
            p.communicate(timeout=float("inf"))
        except OverflowError as e:
            print(e)
    print(lowest() - before, p.communicate())


def negative() -> None:
    for seconds in (-1.5, -1e300):
        try:
            subprocess.run(["sleep", "5"], check=False, capture_output=True, timeout=seconds)
        except subprocess.TimeoutExpired as e:
            print(e.timeout, e)


def main() -> None:
    fed_twice()
    with tempfile.TemporaryDirectory() as base:
        after_a_refusal(base + "/log")
    closed_stream()
    refused_talk()
    negative()


if __name__ == "__main__":
    main()
