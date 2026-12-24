from typing import Any


class Client:
    def __init__(self) -> None:
        self.n: int = 2

    def get_workflows(self, cursor: str | None = None, active: bool | None = None) -> dict[str, Any]:
        self.n -= 1
        return {"data": [self.n, cursor], "nextCursor": "x" if self.n > 0 else None}

    def get_all_pages(self, method, *args, **kwargs) -> list[Any]:
        items = []
        cursor = None
        while True:
            response = method(*args, cursor=cursor, **kwargs)
            items.extend(response.get("data", []))
            cursor = response.get("nextCursor")
            if not cursor:
                break
        return items


def main() -> None:
    client = Client()
    print(client.get_all_pages(client.get_workflows, active=True))


if __name__ == "__main__":
    main()
