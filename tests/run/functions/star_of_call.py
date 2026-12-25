from dataclasses import dataclass


@dataclass
class Client:
    base: str

    def request(self, method: str, path: str) -> tuple[int, str]:
        print("request", method)
        return 200, f"{method} {self.base}{path}"


def emit(status: int, body: str, end: str = ".") -> int:
    print(status, body + end)
    return status


def pair() -> tuple[int, str]:
    return 1, "one"


def numbers() -> list[int]:
    return [1, 2, 3]


def total(*parts: int) -> int:
    return sum(parts)


def handled(client: Client) -> int:
    return emit(*client.request("GET", "/a"), end="!")


def main() -> None:
    client = Client("host")
    emit(*client.request("POST", "/b"))
    code = emit(*pair())
    print(code, handled(client))
    added = total(*numbers())
    print(added)


if __name__ == "__main__":
    main()
