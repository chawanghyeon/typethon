import socket

import requests


def sent(form: dict[str, str | None]) -> list[str]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(1.0)
        try:
            requests.post(f"http://127.0.0.1:{server.getsockname()[1]}/", data=form, timeout=0.3)
        except requests.exceptions.ReadTimeout:
            peer, _ = server.accept()
            lines = peer.recv(65536).decode("latin-1").partition("\r\n\r\n")[0].split("\r\n")
            peer.close()
            return sorted([line for line in lines if line.startswith(("Content-", "Transfer-"))])
    return []


def main() -> None:
    print(sent({"name": "ann", "note": None}))
    print(sent({"note": None}))
    print(sent({}))


if __name__ == "__main__":
    main()
