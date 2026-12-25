import json
from typing import Any


def emit(data) -> None:
    print(json.dumps(data))


def shown(data) -> str:
    return str(data)


def main() -> None:
    row: dict[str, Any] = {"a": 1, "b": "x"}
    emit(row)
    emit({"ok": True})
    print(shown(3), shown("a"))


if __name__ == "__main__":
    main()
