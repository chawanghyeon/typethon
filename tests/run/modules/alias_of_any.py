import json
from typing import Any

JsonValue = Any


def show(x: JsonValue) -> str:
    return json.dumps(x)


def main() -> None:
    print(show({"a": 1}))


if __name__ == "__main__":
    main()
