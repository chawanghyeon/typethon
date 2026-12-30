import re
import subprocess
from urllib.parse import urlsplit


def host_of(text: str) -> str:
    parts = urlsplit(text)
    assert parts.hostname is not None
    return parts.hostname


def port_of(text: str) -> int:
    parts = urlsplit(text)
    if parts.port is None:
        return 80
    return parts.port


def main() -> None:
    print(host_of("http://A.b/"), port_of("http://x:81"), port_of("http://x"))
    for text in ["//q@h:1", "//h"]:
        got = urlsplit(text)
        print(got.port or 5, got.username if got.username is not None else "-", got.port is not None and got.port > 0)
    u = urlsplit("https://example.com:80/a")
    if u.hostname is not None and u.port is not None:
        print(u.hostname.upper(), u.port + 1)
    m = re.match("(a)|(b)", "b")
    if m is not None and m.lastindex is not None:
        print(m.lastindex + 1)
    p = subprocess.Popen(["true"])
    p.wait()
    if p.returncode is not None:
        print(p.returncode + 1)


if __name__ == "__main__":
    main()
