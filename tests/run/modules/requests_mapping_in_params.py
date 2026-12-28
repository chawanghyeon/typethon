import socket
from typing import Any

import requests


def asked(params: dict[str, Any]) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(1.0)
        try:
            requests.get(f"http://127.0.0.1:{server.getsockname()[1]}/find", params=params, timeout=0.3)
        except requests.exceptions.ReadTimeout:
            peer, _ = server.accept()
            line = peer.recv(65536).decode("latin-1").partition("\r\n")[0]
            peer.close()
            return line
    return "answered"


def main() -> None:
    print(asked({"filter": {"size": 1, "color": "red"}, "n": 2}))
    print(asked({"pairs": [[1, 2], [3]], "n": 2}))


if __name__ == "__main__":
    main()
