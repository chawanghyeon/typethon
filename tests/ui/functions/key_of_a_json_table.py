import json
from typing import Any


def command(name: str, data: dict[str, Any]) -> str:
    return json.dumps({"type": name, "data": data})


def save(key, value: str):
    return command("update", {key: json.loads(value)})


def note(key, value: str):
    return json.dumps({key: value, "n": 1})


def gone(key, value: str) -> int:
    table = {key: value}
    return len(table)


def main() -> None:
    print("ready")


if __name__ == "__main__":
    main()
