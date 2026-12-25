import json
from typing import Any

from typethon import own


class JsonValue:
    def __init__(self, x: own[Any]) -> None:
        self.x: Any = x

    def text(self) -> str:
        return json.dumps(self.x)


def main() -> None:
    print(JsonValue({"a": 1}).text())


if __name__ == "__main__":
    main()
