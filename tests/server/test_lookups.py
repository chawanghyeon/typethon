from pathlib import Path

import pytest
from support.native import clean_output, program_c, put_before, run_binary

from typethon import driver

SLOW = """#include <netdb.h>
#include <string.h>
#include <unistd.h>
static int tt_slow_getaddrinfo(const char *host, const char *service, const struct addrinfo *wanted,
                               struct addrinfo **found) {
    if (host && !(wanted->ai_flags & AI_NUMERICHOST)) usleep(200000);
    return getaddrinfo(host && strstr(host, "slow") ? "localhost" : host, service, wanted, found);
}
#define getaddrinfo tt_slow_getaddrinfo
"""
CLIENTS = """import asyncio
import os
import time

import httpx


async def served(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    line = await reader.readline()
    while await reader.readline() != b"\\r\\n":
        pass
    writer.write(b"HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\nConnection: close\\r\\n\\r\\nok")
    await writer.drain()
    writer.close()


async def asked(client: httpx.AsyncClient, port: int, n: int) -> str:
    if n % 3 == 0:
        os.environ["HTTP_PROXY"] = f"http://slow{n}.proxy.test:{port}"
    else:
        os.environ["HTTP_PROXY"] = ""
    response = await client.get(f"http://slow{n}.test:{port}/{n}")
    return response.text


async def main() -> None:
    server = await asyncio.start_server(served, "localhost", 0)
    port = int(server.sockets[0].getsockname()[1])
    async with httpx.AsyncClient() as client:
        print(await asyncio.gather(*[asked(client, port, n) for n in range(12)]))
        start = time.monotonic()
        try:
            await asyncio.wait_for(client.get(f"http://slow.test:{port}/"), 0.01)
        except asyncio.TimeoutError:
            print("late", time.monotonic() - start < 0.1)
    server.close()


if __name__ == "__main__":
    asyncio.run(main())
"""


def built(source: str, kind: str, tmp_path: Path) -> Path:
    flags = [*driver.C_FLAGS, f"-fsanitize={kind}", "-O1", *put_before(tmp_path, SLOW)]
    exe = tmp_path / kind
    driver.compile_c(program_c(source), exe.with_suffix(".c"), flags, exe)
    return exe


@pytest.mark.parametrize("kind", ["address", "thread"])
def test_a_name_that_is_looked_up_shares_nothing_with_the_program(kind: str, tmp_path: Path) -> None:
    done = run_binary(built(CLIENTS, kind, tmp_path))
    if "encountered an incompatible memory layout" in done.stderr:
        pytest.skip("ThreadSanitizer cannot start with the addresses this kernel gives")
    assert clean_output(done).splitlines() == [str(["ok"] * 12), "late True"]


ASKING = """import asyncio
import os
import time

import httpx


async def served(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while await reader.readline() not in (b"\\r\\n", b""):
        pass
    writer.write(b"HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\nConnection: close\\r\\n\\r\\nok")
    await writer.drain()
    writer.close()


async def asked(url: str, timeout: float | None) -> str:
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            response = await client.get(url)
            return response.text
        except httpx.ConnectTimeout:
            return "late"


async def main() -> None:
    server = await asyncio.start_server(served, "127.0.0.1", 0)
    port = int(server.sockets[0].getsockname()[1])
    BODY
    server.close()


if __name__ == "__main__":
    asyncio.run(main())
"""
LATE = """print(await asked(f"http://slow.test:{port}/", 0.05), await asked(f"http://slow.test:{port}/", None))"""
CHANGED = """start = time.monotonic()
    tasks = [asyncio.create_task(asked(f"http://slow{n}.test:{port}/", None)) for n in range(32)]
    await asyncio.sleep(0.02)
    os.environ["CHANGED"] = "1"
    changed = time.monotonic() - start
    answers = [await task for task in tasks]
    print(answers == ["ok"] * 32, changed * 2 < time.monotonic() - start)"""


def test_the_connect_timeout_of_a_client_covers_the_lookup(tmp_path: Path) -> None:
    exe = built(ASKING.replace("BODY", LATE), "address", tmp_path)
    assert clean_output(run_binary(exe)).splitlines() == ["late ok"]


def test_a_variable_is_set_as_soon_as_the_running_lookups_end(tmp_path: Path) -> None:
    exe = built(ASKING.replace("BODY", CHANGED), "address", tmp_path)
    assert clean_output(run_binary(exe)).splitlines() == ["True True"]
