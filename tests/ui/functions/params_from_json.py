import json
from typing import Any


class Client:
    def __init__(self, base: str, scopes=None) -> None:
        self.base = base
        self.scopes = scopes or ["a"]

    def send_text(self, receiver_id, content):
        return self._send(receiver_id, "text", {"content": content})

    def _send(self, receiver_id, kind, content):
        payload = {"to": receiver_id, "type": kind, "body": content, "n": 1}
        return self._post("/messages", payload)

    def _post(self, path: str, body) -> Any:
        return json.loads(json.dumps(body))


def main() -> None:
    c = Client("x")
    print(c.base)


if __name__ == "__main__":
    main()
