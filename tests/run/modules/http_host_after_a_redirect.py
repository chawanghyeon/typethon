import subprocess

import httpx
import requests

SERVER = r"""
import socket

with socket.create_server(("127.0.0.1", 0)) as a, socket.create_server(("127.0.0.1", 0)) as b:
    ports = a.getsockname()[1], b.getsockname()[1]
    print(*ports, flush=True)
    for s in (a, b, a, b, a, b):
        s.settimeout(5)
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            hosts = []
            while (line := f.readline().decode()) not in ("\r\n", ""):
                if line.lower().startswith(("host:", "authorization:")):
                    hosts.append(line.strip())
            found = " | ".join(hosts)
            head = f"HTTP/1.1 {302 if s is a else 200} X\r\nLocation: http://127.0.0.1:{ports[1]}/end\r\n"
            c.sendall(f"{head}Content-Length: {len(found)}\r\nConnection: close\r\n\r\n{found}".encode())
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    first, second = server.stdout.readline().split()
    url = f"http://127.0.0.1:{first}/"
    given = {"Host": "example.test", "Authorization": "Bearer t"}
    print(requests.get(url, headers=given, timeout=5).text.replace(second, "SECOND"))
    print(requests.get(url, timeout=5).text.replace(second, "SECOND"))
    print(httpx.get(url, headers=given, follow_redirects=True, timeout=5).text.replace(second, "SECOND"))
    print(server.wait())


if __name__ == "__main__":
    main()
