import httpx2
from httpx2 import ServerSentEvent


class Signed(httpx2.Auth):
    pass


def shown(event: ServerSentEvent) -> str:
    return event.data


def main() -> None:
    with httpx2.websocket("ws://localhost/") as ws:
        print(ws)
    login = httpx2.BasicAuth("me", "pw")
    print(isinstance(login, httpx2.BasicAuth))


if __name__ == "__main__":
    main()
