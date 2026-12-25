import json
from typing import Any


class Api:
    store: dict[str, Any] = {}
    names: list[str] = ["a"]

    def __init__(self) -> None:
        self.own: dict[str, Any] = {"a": 1}
        self.rows: dict[str, list[int]] = {"a": [1, 2]}

    def send(self, data: Any) -> None:
        print(json.dumps(data))

    def show(self) -> None:
        self.send({"items": self.own, "n": 1})
        self.send(self.store)
        self.send({"items": self.store, "n": 1})
        self.send([self.names, self.store])
        self.send({"row": self.rows.get("a"), "none": self.rows.get("b")})
        self.send({"row": self.rows.get("a", []), "none": self.rows.get("b", [])})
        kept: dict[str, Any] = {"row": self.names.copy()}
        print(kept, self.names)


def main() -> None:
    a = Api()
    a.show()
    a.store["k"] = {"z": 1}
    a.show()


if __name__ == "__main__":
    main()
