import asyncio
import subprocess

import httpx
import requests

SERVER = r"""
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(3):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            size, mark = 0, b""
            while (line := f.readline().strip()) != b"":
                name, _, value = line.partition(b": ")
                if name.lower() == b"content-length":
                    size = int(value)
                if name.lower() == b"content-type":
                    mark = value.partition(b"boundary=")[2]
            body = f.read(size).replace(mark, b"MARK")
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
"""


async def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    url = f"http://127.0.0.1:{int(server.stdout.readline())}/"
    async with httpx.AsyncClient(timeout=5.0) as client:
        data = {"a\\b": "1", 'q"\tr': "2", "line\r\n\x1b": "3\\"}
        r = await client.post(url, data=data, files={"f\\": ("n\\m\t.txt", b"x", "text/plain")})
        print(r.text.split("\r\n"))
        r = await client.post(url, files={"empty": ("", b"nameless"), "typed": ("", b"t", "a/b"), "bare": b"b"})
        print(r.text.split("\r\n"))
    sent = {"empty": ("", b"nameless"), 'q"\t\\': ("n\\\t\r", b"x"), "bare": b"b"}
    print(requests.post(url, files=sent, timeout=5).content.split(b"\r\n"))
    print(server.wait())


if __name__ == "__main__":
    asyncio.run(main())
