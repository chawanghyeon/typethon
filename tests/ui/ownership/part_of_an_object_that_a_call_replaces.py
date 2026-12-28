import json
from typing import Any


class Store:
    def __init__(self) -> None:
        self.doc: Any = json.loads('{"rules": [1]}')

    def load(self) -> None:
        self.doc = json.loads('{"rules": [9]}')

    def change(self) -> None:
        rules = self.doc["rules"]
        self.load()
        rules.append(2)
        print("old", json.dumps(rules))


def main() -> None:
    s = Store()
    s.change()
    print("now", json.dumps(s.doc))


if __name__ == "__main__":
    main()
