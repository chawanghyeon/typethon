def keep(names: list[str], allowed: set[str] = None) -> list[str]:
    if allowed is None:
        return names[:]
    return [n for n in names if n in allowed]


class Request:
    def __init__(self, line: str, headers: dict = None, body: str = None) -> None:
        self.line = line
        self.headers = headers or {}
        self.body = body


def main() -> None:
    print(keep(["a"]), keep(["a", "b"], {"b"}))
    r = Request("a", {"b": "c"})
    print(r.headers, r.body)


if __name__ == "__main__":
    main()
