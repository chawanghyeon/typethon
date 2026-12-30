class Refused(Exception):
    def __init__(self, port: int) -> None:
        super().__init__(f"port {port}")
        self.port: int = port


class Shut(Exception):
    pass


class Locked(Shut):
    pass


class Broken(Exception):
    pass


class Client:
    def __init__(self) -> None:
        self.failed: list[Refused] = []


def connect(port: int) -> None:
    raise Refused(port)


def retried() -> None:
    last: Refused | None = None
    for port in range(3):
        try:
            connect(port)
        except Refused as e:
            last = e
    raise RuntimeError("no port") from last


def reported(first: Shut | None, text: str) -> None:
    raise Broken("no port") from first


def told(text: str) -> None:
    raise Broken("no text") from text


def gathered(client: Client) -> list[Refused]:
    found: list[Refused] = []
    try:
        connect(1)
    except Refused as e:
        found.append(e)
    return found


def main() -> None:
    print(len(gathered(Client())))
    retried()


if __name__ == "__main__":
    main()
