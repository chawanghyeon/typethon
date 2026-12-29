import json
from typing import Any


class Ward:
    def __init__(self) -> None:
        self.names = set()
        self.beds = {}

    def add(self, item: dict[str, Any]) -> None:
        self.names.add(item["name"])
        self.beds[item["name"]] = 2


def main() -> None:
    ward = Ward()
    ward.add(json.loads('{"name": "Ada"}'))
    print(ward.names, ward.beds)


if __name__ == "__main__":
    main()
