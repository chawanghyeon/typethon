import errno
import os
import subprocess
from pathlib import Path

import pytest
from support.native import program_c, put_before

from typethon import driver

MEMORY = ("malloc", "realloc", "calloc")
POINTERS = ("fopen", "fdopen", "opendir", "fdopendir", "readdir")
NUMBERS = (
    *("open", "openat", "read", "write", "pipe", "socketpair", "fork", "socket", "bind", "listen", "accept", "connect"),
    *("send", "recv", "sendto", "recvfrom", "kqueue", "kevent", "epoll_create1", "epoll_ctl", "epoll_wait"),
    *("fstat", "stat", "lstat", "fstatat", "unlink", "unlinkat", "mkdir", "rename", "waitpid"),
    *("getsockname", "getpeername", "pthread_create", "dup", "dup2", "lseek", "ftruncate"),
)
HEADER = """
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if __APPLE__
#include <sys/event.h>
#else
#include <malloc.h>
#include <sys/epoll.h>
#endif
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <poll.h>
static long tt_fails_left = -1, tt_fails_seen;
static int tt_fails_error, tt_fails_memory;
__attribute__((constructor)) static void tt_fails_start(void) {
    tt_fails_left = atol(getenv("FAULT_AT"));
    tt_fails_error = atoi(getenv("FAULT_ERROR"));
    tt_fails_memory = tt_fails_error == ENOMEM;
}
__attribute__((destructor)) static void tt_fails_end(void) {
    if (getenv("FAULT_COUNT")) dprintf(2, "%ld\\n", tt_fails_seen);
}
static int tt_fails(const char *call, int memory) {
    if (memory != tt_fails_memory) return 0;
    int here = __atomic_fetch_add(&tt_fails_seen, 1, __ATOMIC_SEQ_CST) == tt_fails_left;
    if (here) dprintf(2, "%s\\n", call);
    if (here) errno = tt_fails_error;
    return here;
}
"""
POLLED = """
static int tt_fails_poll(struct pollfd *fds, nfds_t n, int limit) {
    return tt_fails("poll", 0) ? -1 : poll(fds, n, limit);
}
#define poll(...) TT_FAILS_POLL(__VA_ARGS__, 3, 2)(__VA_ARGS__)
#define TT_FAILS_POLL(a, b, c, n, ...) TT_FAILS_POLL_##n
#define TT_FAILS_POLL_3 tt_fails_poll
#define TT_FAILS_POLL_2 poll
"""
PROGRAMS = {
    "files": """
import gzip
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def written(folder: Path) -> None:
    with open(folder / "a.txt", "w") as f:
        f.write("line\\n" * 2000)
    with open(folder / "a.txt") as f:
        print(sum(len(line) for line in f))
    (folder / "b").mkdir()
    (folder / "b" / "c.gz").write_bytes(gzip.compress(b"text" * 100, mtime=0))
    print(sorted(os.listdir(folder)), sorted(os.listdir(folder / "b")))
    print(len(gzip.decompress((folder / "b" / "c.gz").read_bytes())))
    shutil.copytree(folder / "b", folder / "d")
    print(os.stat(folder / "a.txt").st_size, [e.name for e in os.scandir(folder / "d")])


def asked(folder: Path) -> None:
    done = subprocess.run(["cat"], input="x" * 100000, capture_output=True, text=True)
    print(len(done.stdout), done.returncode)
    with subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as talked:
        print(len(talked.communicate(b"y" * 100000)[0]), talked.returncode)
    conn = sqlite3.connect(folder / "a.db")
    conn.execute("create table t (n integer, s text)")
    conn.execute("insert into t values (?, ?)", (1, "a"))
    row: tuple[int, str] | None = conn.execute("select n, s from t").fetchone()
    print(row)
    conn.close()


def counted() -> None:
    value: Any = json.loads(json.dumps({"a": [1, 2.5, "x" * 100], "b": {"c": None}}))
    names = {f"key{i}": [i] * 10 for i in range(200)}
    print(value, len(names), len(re.findall(r"(\\w)+\\d", "ab1 cd2" * 50)))


def main() -> None:
    for step in range(3):
        try:
            with tempfile.TemporaryDirectory() as name:
                if step == 0:
                    written(Path(name))
                elif step == 1:
                    asked(Path(name))
                else:
                    counted()
        except (OSError, MemoryError, sqlite3.Error, ValueError, subprocess.SubprocessError) as e:
            print(type(e).__name__)


if __name__ == "__main__":
    main()
""",
    "sockets": """
import asyncio

import httpx


async def served(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while await reader.readline() not in (b"\\r\\n", b""):
            pass
        writer.write(b"HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\nConnection: close\\r\\n\\r\\nok")
        await writer.drain()
    except OSError:
        pass
    writer.close()


async def child() -> int:
    process = await asyncio.create_subprocess_exec("cat", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
    out, _ = await process.communicate(b"x" * 1000)
    return len(out)


async def asked() -> None:
    server = await asyncio.start_server(served, "127.0.0.1", 0)
    try:
        port = int(server.sockets[0].getsockname()[1])
        async with httpx.AsyncClient(timeout=1.0) as client:
            for host in ("127.0.0.1", "localhost"):
                print((await client.get(f"http://{host}:{port}/")).text)
        print(await child() in (0, 1000))
    finally:
        server.close()


async def main() -> None:
    try:
        await asyncio.wait_for(asked(), 3.0)
    except (OSError, MemoryError, RuntimeError, httpx.HTTPError, asyncio.TimeoutError) as e:
        print(type(e).__name__)


if __name__ == "__main__":
    asyncio.run(main())
""",
}
ERRORS = (errno.ENOMEM, errno.EMFILE, errno.EINTR)
TRIED = 150


def header() -> str:
    refused = {**dict.fromkeys(MEMORY + POINTERS, "NULL"), **dict.fromkeys(NUMBERS, "-1"), "pthread_create": "EAGAIN"}
    given = [(f'"{name}", {int(name in MEMORY)}', name, no) for name, no in refused.items()]
    lines = [f"#define {name}(...) (tt_fails({said}) ? {no} : ({name})(__VA_ARGS__))\n" for said, name, no in given]
    return HEADER + "".join(lines) + POLLED


def faulted(exe: Path, at: int, error: int, **more: str) -> subprocess.CompletedProcess[str]:
    given = {**os.environ, "FAULT_AT": str(at), "FAULT_ERROR": str(error), **more}
    return subprocess.run([exe], env=given, check=False, capture_output=True, text=True, timeout=20)


@pytest.mark.parametrize("name", PROGRAMS)
def test_a_call_of_the_system_that_fails_ends_in_an_exception_or_a_panic(name: str, tmp_path: Path) -> None:
    flags = [*driver.executable_flags(sanitize=True, count_allocs=True), "-O0"]
    flags += put_before(tmp_path, header())
    exe = tmp_path / name
    driver.compile_c(program_c(PROGRAMS[name]), exe.with_suffix(".c"), flags, exe)
    broken: list[object] = []
    for error in ERRORS:
        whole = faulted(exe, -1, error, FAULT_COUNT="1")
        count = int(whole.stderr.splitlines()[-1])
        assert whole.returncode == 0
        said = set(whole.stdout.splitlines())
        for at in range(0, count, max(1, count // TRIED)):
            done = faulted(exe, at, error)
            told = any(line.startswith(("panic", "Traceback")) for line in done.stderr.splitlines())
            ended = done.returncode == 0 or (done.returncode == 101 and told)
            if not ended or "Sanitizer" in done.stderr or "runtime error" in done.stderr:
                broken.append((error, at, done.returncode, done.stderr[:300]))
            shown = [line for line in done.stdout.splitlines() if line not in said]
            wrong = [line for line in shown if not line.endswith(("Error", "Timeout"))]
            if wrong and done.returncode == 0 and len(done.stderr.splitlines()) == 1:
                broken.append((error, at, wrong, done.stderr[:300]))
    assert broken == []
