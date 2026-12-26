import json
from typing import Any


class Client:
    def __init__(self, ok: bool) -> None:
        self.ok: bool = ok

    def request(self, text: str) -> Any:
        return read(text) if self.ok else "off"


def read(text: str) -> Any:
    if text == "":
        return "nothing"
    data = json.loads(text)
    return data.get("data", data)


def first(text: str, limit: int) -> Any | None:
    if limit == 0:
        return None
    if limit == 1:
        return 1
    return json.loads(text)[0]


def either(text: str, plain: bool) -> Any:
    return text if plain else json.loads(text)


def main() -> None:
    print(read('{"data": {"n": 1}}'), read(""))
    found = Client(True).request('{"data": [1, 2]}')
    print(isinstance(found, dict), isinstance(found, list), found)
    print(Client(False).request(""))
    print(first("[[3]]", 0), first("[[3]]", 1), first("[[3]]", 2))
    print(either("[1]", True), either("[1]", False))


if __name__ == "__main__":
    main()
