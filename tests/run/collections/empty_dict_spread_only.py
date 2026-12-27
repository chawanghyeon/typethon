class Client:
    def __init__(self, key: str) -> None:
        self.key: str = key

    def headers(self) -> dict[str, str]:
        return {"Accept": "json", "Key": self.key}

    def merged(self) -> dict[str, str]:
        extra = {}
        return {**self.headers(), **extra}

    def with_token(self, token: str | None) -> dict[str, str]:
        extra = {}
        found: dict[str, str] = {}
        for attempt in (1, 2):
            headers = {**extra, "Token": token or "", "Attempt": str(attempt)}
            found.update(headers)
        return found


def counted(names: list[str]) -> dict[str, int]:
    start = {}
    more = {**start, "all": len(names)}
    more["last"] = 1
    return more


def filled(names: list[str]) -> dict[str, int]:
    seen = {}
    shown = {**seen, "none": 0}
    for name in names:
        seen[name] = len(name)
    return {**shown, **seen}


def main() -> None:
    client = Client("k")
    print(client.merged(), client.with_token(None), client.with_token("t"))
    print(counted(["a", "b"]), filled(["a", "bcd"]))


if __name__ == "__main__":
    main()
