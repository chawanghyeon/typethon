import os
import socket

import requests


def listener() -> socket.socket:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    server.settimeout(0.5)
    return server


def address(server: socket.socket) -> str:
    return f"http://127.0.0.1:{server.getsockname()[1]}"


def heard(name: str, server: socket.socket) -> None:
    try:
        peer, _ = server.accept()
    except TimeoutError:
        print(name, "heard nothing")
        return
    peer.settimeout(0.5)
    asked = peer.recv(65536).decode("latin-1").split(" ")[1]
    print(name, "was asked for", "a whole address" if asked.startswith("http://") else asked)
    peer.close()


def main() -> None:
    target, proxy = listener(), listener()
    os.environ["no_proxy"] = "none.test"
    os.environ["http_proxy"] = address(proxy)
    try:
        requests.get(address(target) + "/a", proxies={"http": ""}, timeout=0.3)
    except requests.exceptions.ReadTimeout:
        print("no answer")
    heard("target", target)
    heard("proxy", proxy)


if __name__ == "__main__":
    main()
