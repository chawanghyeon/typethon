import httpx
from typing import Any


class Client:
    def __init__(self) -> None:
        self.http: httpx.Client = httpx.Client()

    def send(self, method: str, path: str, **kwargs: Any) -> int:
        return self.http.request(method, path, **kwargs).status_code


class Report:
    def __init__(self, client: Client) -> None:
        self.client: Client = client

    def post(self) -> int:
        return self.client.send("POST", "/reports", json={"a": 1})


def fetch(client: "Client | None") -> int:
    assert client is not None
    return client.send("GET", "/reports", params={"q": "x"})
