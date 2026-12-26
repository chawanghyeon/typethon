from pathlib import Path

import pytest
from support.native import clean_output, program_c, run_binary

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


@pytest.mark.parametrize("kind", ["address", "thread"])
def test_a_name_that_is_looked_up_shares_nothing_with_the_program(kind: str, tmp_path: Path) -> None:
    header = tmp_path / "slow.h"
    header.write_text(SLOW)
    flags = [*driver.C_FLAGS, f"-fsanitize={kind}", "-O1", "-include", str(header)]
    exe = tmp_path / kind
    driver.compile_c(program_c(CLIENTS), exe.with_suffix(".c"), flags, exe)
    assert clean_output(run_binary(exe)).splitlines() == [str(["ok"] * 12), "late True"]
